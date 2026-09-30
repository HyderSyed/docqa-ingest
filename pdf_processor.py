"""Convert PDFs to markdown chunks (one file per content element) using a Claude vision model.

Every page is rendered to an image and sent to the model with the rules in prompt.py; the model returns a JSON array of
chunks, each ending with a [Source: ...] line. Needs ANTHROPIC_API_KEY.

    python pdf_processor.py pdfs/my-report.pdf --title "My Report 2025" --pages 5,12   # quick test
    python pdf_processor.py pdfs/my-report.pdf --title "My Report 2025"                # the whole document

Output: chunks/<pdf name>/0001.md, 0002.md, ...   Finished pages are cached in chunks/.cache/ so a stopped run resumes.
"""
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

import fitz

from prompt import (
    EXTRACTION_PROMPT, LABEL_INSTRUCTION_KNOWN, LABEL_INSTRUCTION_UNKNOWN,
    RETRY_ATTEMPTS, RETRY_DELAY_SECONDS,
)

_LABEL_UNKNOWN = "unknown"

MAX_WORKERS = 10
ANTHROPIC_MODEL = "claude-opus-5-5"
OUT_ROOT = Path(os.environ.get("CHUNKS_OUT", "chunks"))

logger = logging.getLogger("pdf_processor")


def _extract_page_number(page: fitz.Page) -> int | None:
    text = page.get_text().strip()
    tokens = text.split()
    if tokens and re.match(r'^\d+$', tokens[0]):
        return int(tokens[0])
    h = page.rect.height
    candidates = []
    for block in page.get_text("blocks"):
        if block[1] > h * 0.92:
            m = re.match(r'^(\d+)\s', block[4].strip())
            if m:
                candidates.append(int(m.group(1)))
    return max(candidates) if candidates else None


def _build_label_map(doc: fitz.Document) -> dict[int, str]:
    raw: dict[int, int] = {}
    for i in range(doc.page_count):
        num = _extract_page_number(doc[i])
        if num is not None:
            raw[i + 1] = num

    label_map: dict[int, str] = {}
    for physical in range(1, doc.page_count + 1):
        if physical in raw:
            label_map[physical] = f"Page {raw[physical]}"
        else:
            prev = max((p for p in raw if p < physical), default=None)
            nxt = min((p for p in raw if p > physical), default=None)
            if prev is not None and nxt is not None:
                label_map[physical] = f"Page {raw[prev] + (physical - prev)}"
            else:
                label_map[physical] = _LABEL_UNKNOWN
    return label_map


def _title_from_path(pdf_path: Path) -> str:
    return pdf_path.stem.replace("-", " ").replace("_", " ").title()


def generate_markdown(pdf_path: Path, only_pages: list[int] | None = None, title: str | None = None) -> Path:
    """Convert a single PDF to individual markdown chunk files under chunks/<pdf stem>/."""
    chunks_dir = OUT_ROOT / pdf_path.stem
    logger.info("Generating chunks: %s -> %s", pdf_path, chunks_dir)
    try:
        _generate_chunks(pdf_path, chunks_dir, only_pages, title)
    except Exception as exc:
        logger.exception("Failed to generate chunks for %s: %s", pdf_path, exc)
        chunks_dir.mkdir(parents=True, exist_ok=True)
        (chunks_dir / "error.txt").write_text(f"Conversion failed for: {pdf_path}\n\nError: {exc}\n")
        raise
    return chunks_dir


def _generate_chunks(pdf_path: Path, chunks_dir: Path, only_pages: list[int] | None, title: str | None) -> None:
    doc = fitz.open(pdf_path)
    total_pages = doc.page_count
    doc_title = title or _title_from_path(pdf_path)
    logger.info("Opened PDF %s: %d page(s), title: %s", pdf_path, total_pages, doc_title)

    label_map = _build_label_map(doc)
    logger.info("Label map built - unknown pages: %s", [p for p, l in label_map.items() if l == _LABEL_UNKNOWN])

    pages = only_pages or list(range(1, total_pages + 1))
    pages_images = [(n, doc[n - 1].get_pixmap(dpi=200).tobytes("png")) for n in pages]
    doc.close()

    results: dict[int, list[str]] = {}

    # Per-page cache: completed pages survive a failed run and are reused on the next one.
    # Keyed by a hash of the prompt + model + title so changing any of them invalidates it.
    key = hashlib.sha256((EXTRACTION_PROMPT + ANTHROPIC_MODEL + doc_title).encode()).hexdigest()[:12]
    cache_dir = OUT_ROOT / ".cache" / pdf_path.stem / key
    cache_dir.mkdir(parents=True, exist_ok=True)

    def _process_page(args):
        pnum, img = args
        cache_file = cache_dir / f"page_{pnum:04d}.json"
        if cache_file.exists():
            return pnum, json.loads(cache_file.read_text(encoding="utf-8"))
        chunks = _extract_page_chunks(img, pnum, doc_title, label_map[pnum])
        cache_file.write_text(json.dumps(chunks), encoding="utf-8")
        return pnum, chunks

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(_process_page, item): item[0] for item in pages_images}
        for future in as_completed(futures):
            pnum, chunks = future.result()
            results[pnum] = chunks
            logger.info("Page %d/%d complete - %d chunks", pnum, total_pages, len(chunks))

    chunks_dir.mkdir(parents=True, exist_ok=True)
    for old_file in chunks_dir.iterdir():  # delete existing chunks before writing new ones
        if old_file.is_file():
            old_file.unlink()

    chunk_index = 0
    for page_num in pages:
        for content in results[page_num]:
            chunk_index += 1
            (chunks_dir / f"{chunk_index:04d}.md").write_text(content, encoding="utf-8")

    logger.info("Chunks written: source=%s, dir=%s, total_chunks=%d, pages=%d",
                pdf_path, chunks_dir, chunk_index, total_pages)


def _call_model(prompt_text: str, image_b64: str) -> str:
    content = [
        {"type": "text", "text": prompt_text},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": image_b64}},
    ]
    import anthropic
    resp = anthropic.Anthropic().messages.create(
        model=ANTHROPIC_MODEL, max_tokens=8000, messages=[{"role": "user", "content": content}]
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _extract_page_chunks(image_bytes: bytes, page_num: int, doc_title: str, label: str) -> list[str]:
    label_instruction = (LABEL_INSTRUCTION_UNKNOWN if label == _LABEL_UNKNOWN
                         else LABEL_INSTRUCTION_KNOWN.format(label=label))
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")
    prompt_text = EXTRACTION_PROMPT.format(title=doc_title, label=label, label_instruction=label_instruction)

    last_exc: Exception = RuntimeError("No attempts made")
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            raw_text = _call_model(prompt_text, image_b64)

            if raw_text.startswith("```"):
                raw_text = raw_text.split("\n", 1)[1].rsplit("```", 1)[0]

            try:
                chunks = json.loads(raw_text)
            except json.JSONDecodeError:
                # Repair invalid backslash escapes (e.g. LaTeX-style or stray "\") and retry parsing.
                fixed = re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r'\\\\', raw_text)
                chunks = json.loads(fixed)

            if isinstance(chunks, list):
                return chunks
            return []
        except Exception as exc:
            last_exc = exc
            if attempt < RETRY_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)

    raise RuntimeError(
        f"Model call failed on page {page_num} after {RETRY_ATTEMPTS} attempts: {last_exc}"
    ) from last_exc


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Convert a PDF to markdown chunks with a Claude vision model.")
    ap.add_argument("pdf", nargs="+", type=Path)
    ap.add_argument("--title", help="document title used in the citations (default: derived from the file name); "
                                    "with several PDFs it applies to all of them, so pass one PDF per run")
    ap.add_argument("--pages", help="physical pages to process, e.g. 5,12,30 (for testing)")
    args = ap.parse_args()
    if "ANTHROPIC_API_KEY" not in os.environ:
        sys.exit("Set ANTHROPIC_API_KEY first.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    pages = [int(p) for p in args.pages.split(",")] if args.pages else None
    for pdf in args.pdf:
        generate_markdown(pdf, pages, args.title)
