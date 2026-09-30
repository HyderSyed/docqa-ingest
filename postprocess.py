"""Merge split chunks in chunks/<pdf>/ without calling the model.

1. Panels of one numbered figure (same "Figure N" and page, adjacent chunks) -> ONE chunk.
2. A lead-in paragraph ending with ":" whose bullet list continues on the next page -> ONE chunk.

Raw chunks are copied to chunks_raw/<pdf>/ the first time. Chunks are then renumbered.
If you re-run pdf_processor.py for a document, delete chunks_raw/<pdf>/ first, or the old copy will be merged again.

    python postprocess.py chunks/my-report chunks/another-report
"""
import re
import shutil
import sys
from pathlib import Path

CITE = re.compile(r"\n*(\[Source: ([^\]]*)\])\s*$")
FIG_TITLE = re.compile(r"^\*\*Figure (\d+)\.\*\*", re.M)


def parse(text):
    m = CITE.search(text)
    body, cite = text[:m.start()].strip(), m.group(1)
    parts = [p.strip() for p in m.group(2).split(", ")]
    return body, cite, parts  # parts = [title, page-label, identifier...]


def merge_figures(chunks):
    out, i = [], 0
    while i < len(chunks):
        body, cite, parts = parse(chunks[i])
        fig = FIG_TITLE.search(body)
        if not fig or len(parts) < 3 or not parts[2].startswith("Figure"):
            out.append(chunks[i]); i += 1; continue
        j = i + 1
        while j < len(chunks):
            b2, _, p2 = parse(chunks[j])
            f2 = FIG_TITLE.search(b2)
            if f2 and f2.group(1) == fig.group(1) and p2[1] == parts[1]:
                j += 1
            else:
                break
        if j - i == 1:
            out.append(chunks[i]); i += 1; continue

        pre, titles, rests = [], [], []
        for k in range(i, j):
            b, _, _ = parse(chunks[k])
            f = FIG_TITLE.search(b)
            pre.append(b[:f.start()].strip())
            line_end = b.find("\n", f.start())
            titles.append(b[f.start():line_end if line_end != -1 else len(b)])
            rests.append([p for p in re.split(r"\n\s*\n", b[line_end:].strip()) if p] if line_end != -1 else [])
        # paragraphs shared by every panel (subtitle at the top, source note at the bottom) are kept once
        lead = 0
        while all(len(r) > lead and r[lead] == rests[0][lead] for r in rests):
            lead += 1
        trail = 0
        while all(len(r) - lead > trail and r[-1 - trail] == rests[0][-1 - trail] for r in rests):
            trail += 1
        panels = ["\n\n".join(r[lead:len(r) - trail]) for r in rests]
        pieces = [" ".join(pre), titles[0]] + rests[0][:lead] + panels + (rests[0][len(rests[0]) - trail:] if trail else [])
        pieces.append(f"[Source: {parts[0]}, {parts[1]}, {parts[2]}]")
        out.append("\n\n".join(p for p in pieces if p))
        i = j
    return out


def merge_bullets(chunks):
    """Lead-in ending with ':' + bullet chunk on a later page (footnote chunks may sit in between)."""
    out, i = [], 0
    while i < len(chunks):
        body, cite, parts = parse(chunks[i])
        if body.rstrip().endswith(":") and "|---" not in body:
            k = i + 1
            while k < len(chunks) and parse(chunks[k])[2][-1] == "Footnote":
                k += 1
            if k < len(chunks):
                b2, _, p2 = parse(chunks[k])
                if re.match(r"^(-|•|\*)\s", b2) and p2[1] != parts[1]:
                    out.append(body + "\n\n" + b2 + "\n\n" + cite)
                    out.extend(chunks[i + 1:k])  # keep any footnote chunks in place
                    i = k + 1
                    continue
        out.append(chunks[i]); i += 1
    return out


def main(dirs):
    for d in map(Path, dirs):
        raw = Path("chunks_raw") / d.name
        files = sorted(d.glob("*.md"))
        if not raw.exists():
            raw.mkdir(parents=True)
            for f in files:
                shutil.copy2(f, raw / f.name)
        chunks = [f.read_text(encoding="utf-8") for f in sorted(raw.glob("*.md"))]  # always start from raw
        merged = merge_bullets(merge_figures(chunks))
        for f in files:
            f.unlink()
        for n, c in enumerate(merged, 1):
            (d / f"{n:04d}.md").write_text(c, encoding="utf-8")
        print(f"{d.name}: {len(chunks)} raw -> {len(merged)} chunks")


if __name__ == "__main__":
    main(sys.argv[1:])
