"""Quick sanity check of a chunks folder before you embed it.

    python check_chunks.py chunks
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "chunks")
files = sorted(root.rglob("*.md"))
if not files:
    sys.exit(f"No .md files under {root}")

no_source, tiny, huge, ends_colon = [], [], [], []
for f in files:
    text = f.read_text(encoding="utf-8")
    body = re.sub(r"\n*\[Source:[^\]]*\]\s*$", "", text).strip()
    if not re.search(r"\[Source: [^\]]+\]\s*$", text):
        no_source.append(f)
    if len(body) < 40:
        tiny.append(f)
    if len(text) > 6000:
        huge.append(f)
    if body.endswith(":"):
        ends_colon.append(f)

sizes = sorted(len(f.read_text(encoding="utf-8")) for f in files)
print(f"{len(files)} chunks | median {sizes[len(sizes) // 2]} chars | largest {sizes[-1]} chars")
for name, group, hint in [
    ("without a [Source: ...] line", no_source, "citations will be missing"),
    ("under 40 characters", tiny, "often stray headings or page furniture"),
    ("over 6000 characters", huge, "may be truncated by some embedding models"),
    ("ending with a colon", ends_colon, "a list may have been cut off, e.g. across a page break"),
]:
    print(f"- {len(group):4d} {name}" + (f"  ({hint})" if group else ""))
    for f in group[:5]:
        print(f"      {f}")
