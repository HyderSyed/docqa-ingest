"""Turn PDFs into markdown chunks (one .md file per chunk) with a Claude vision model.

    python pdf_to_chunks.py my-report.pdf --title "My Report 2025" --pages 3,5-7     # try a few pages first
    python pdf_to_chunks.py my-report.pdf --title "My Report 2025"                   # the whole document

Output: chunks/<pdf name>/0001.md, 0002.md, ...   (each chunk ends with a [Source: ...] line)
Needs ANTHROPIC_API_KEY. Finished pages are cached in .cache/, so an interrupted run resumes where it stopped.
"""
import argparse
import base64
import hashlib
import json
import logging
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic
import fitz  # PyMuPDF

from prompt import EXTRACTION_PROMPT

DEFAULT_MODEL = "claude-opus-5-5"
RETRIES = 3
RETRY_DELAY_SECONDS = 5

log = logging.getLogger("pdf_to_chunks")


def parse_pages(spec: str | None, total: int) -> list[int]:
    """'3,5-7' -> [3, 5, 6, 7]; None -> every page."""
    if not spec:
        return list(range(1, total + 1))
    pages: list[int] = []
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        pages += range(int(a), int(b or a) + 1)
    bad = [p for p in pages if not 1 <= p <= total]
    if bad:
        sys.exit(f"Page(s) {bad} are outside 1..{total}")
    return sorted(set(pages))


def parse_json_array(text: str) -> list[str]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("no JSON array in the model's reply")
    body = text[start:end + 1]
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        # repair stray backslashes (for example from LaTeX-like text) and try once more
        data = json.loads(re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r"\\\\", body))
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise ValueError("the reply is not a JSON array of strings")
    return data


def extract_page(client, model: str, png: bytes, title: str, label: str) -> list[str]:
    prompt = EXTRACTION_PROMPT.format(title=title, label=label)
    content = [
        {"type": "text", "text": prompt},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                     "data": base64.b64encode(png).decode()}},
    ]
    last: Exception = RuntimeError("no attempt made")
    for attempt in range(1, RETRIES + 1):
        try:
            reply = client.messages.create(model=model, max_tokens=8000, messages=[{"role": "user", "content": content}])
            # replies can begin with a non-text block (for example reasoning), so join the text blocks
            text = "".join(b.text for b in reply.content if b.type == "text")
            return [c.strip() for c in parse_json_array(text) if c.strip()]
        except Exception as exc:  # noqa: BLE001 - retried, then re-raised with context below
            last = exc
            if attempt < RETRIES:
                time.sleep(RETRY_DELAY_SECONDS)
    raise RuntimeError(f"{label}: failed after {RETRIES} attempts: {last}") from last


def ensure_source_line(chunk: str, title: str, label: str) -> str:
    """Guarantee every chunk ends with a [Source: ...] line, adding a plain one if the model left it out."""
    if re.search(r"\[Source: [^\]]+\]\s*$", chunk):
        return chunk
    return f"{chunk}\n\n[Source: {title}, {label}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--title", help="document title used in the citations (default: the file name)")
    ap.add_argument("--pages", help="physical pages to process, e.g. 3,5-7 (default: all)")
    ap.add_argument("--page-offset", type=int, default=0,
                    help="printed page number = physical page + offset (for example -2 if two cover pages are unnumbered)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", type=Path, default=Path("chunks"))
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--workers", type=int, default=4, help="parallel requests")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if "ANTHROPIC_API_KEY" not in os.environ:
        sys.exit("Set ANTHROPIC_API_KEY first.")

    title = args.title or args.pdf.stem.replace("_", " ").replace("-", " ").title()
    doc = fitz.open(args.pdf)
    pages = parse_pages(args.pages, doc.page_count)
    images = {n: doc[n - 1].get_pixmap(dpi=args.dpi).tobytes("png") for n in pages}
    doc.close()

    key = hashlib.sha256(f"{EXTRACTION_PROMPT}|{args.model}|{args.dpi}|{title}|{args.page_offset}".encode()).hexdigest()[:12]
    cache = Path(".cache") / args.pdf.stem / key
    cache.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()

    def work(n: int) -> tuple[int, list[str]]:
        cached = cache / f"page_{n:04d}.json"
        if cached.exists():
            return n, json.loads(cached.read_text(encoding="utf-8"))
        label = f"Page {n + args.page_offset}"
        chunks = [ensure_source_line(c, title, label) for c in extract_page(client, args.model, images[n], title, label)]
        cached.write_text(json.dumps(chunks), encoding="utf-8")
        return n, chunks

    results: dict[int, list[str]] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(work, n) for n in pages]):
            n, chunks = future.result()   # any page failure stops the run; finished pages stay cached
            results[n] = chunks
            log.info("page %d done - %d chunks (%d/%d pages)", n, len(chunks), len(results), len(pages))

    out_dir = args.out / args.pdf.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.md"):
        old.unlink()
    total = 0
    for n in pages:
        for chunk in results[n]:
            total += 1
            (out_dir / f"{total:04d}.md").write_text(chunk, encoding="utf-8")
    log.info("wrote %d chunks to %s", total, out_dir)


if __name__ == "__main__":
    main()
