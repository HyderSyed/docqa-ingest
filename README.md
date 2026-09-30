# docqa-ingest

Prepare your PDFs for the question-answering assistant in the companion repository **docqa-aws**:

1. **PDF → markdown chunks.** A Claude vision model reads each page image and returns small, self-contained chunks
   (paragraphs, lists with their lead-in sentence, whole tables and charts as markdown, footnotes ...). Each chunk is saved as one
   `.md` file and ends with a source line: `[Source: <title>, Page N, <heading or figure title>]`.
2. **Chunks → embeddings.** Every chunk is embedded with OpenAI `text-embedding-3-large` and saved to one file.

Everything here runs **on your own computer**. Nothing is uploaded anywhere except the page images and text sent to the two
model APIs. This repository contains no documents.

## What you need

- **Python 3.12** and a terminal (Git Bash or PowerShell on Windows).
- An **Anthropic API key** (reads the pages) and an **OpenAI API key** (creates the embeddings), each with some credit.
- Your **PDF files**. Text-based and scanned PDFs both work, because the model reads page *images*.

### Cost and time

The vision model is called **once per page**, and the embedding step is cheap. A 100-page document means about 100 vision
calls, so try a few pages first and check your provider's pricing. `--workers 4` runs four pages at a time; a page usually takes
a few seconds to a minute.

## Procedure

### 1. Set up

```bash
git clone https://github.com/<you>/docqa-ingest.git
cd docqa-ingest
python -m venv .venv
source .venv/bin/activate          # Git Bash / macOS / Linux.  PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

export ANTHROPIC_API_KEY='...'     # PowerShell: $env:ANTHROPIC_API_KEY = '...'
export OPENAI_API_KEY='...'        # PowerShell: $env:OPENAI_API_KEY = '...'
```

Keys live only in that terminal window. Never write them into a file that is committed.

### 2. Add your PDFs

Put them in a `pdfs/` folder (it is ignored by git):

```
pdfs/
  handbook-2025.pdf
  faq.pdf
```

### 3. Find the page offset

Citations say "Page N". Open the PDF and compare the **printed** page number with the viewer's page counter. If the first
printed page "1" is the 3rd page of the file, the offset is `-2` (printed = physical + offset). If they match, use `0`
(the default).

### 4. Try a few pages first

Pick pages that are hard: a big table, a chart, a list, a footnote page.

```bash
python pdf_to_chunks.py pdfs/handbook-2025.pdf --title "Handbook 2025" --pages 5,12 --page-offset -2
```

Look at the files in `chunks/handbook-2025/`. You should see, for each page:

- one chunk per paragraph, copied exactly;
- a list **together with** the sentence that introduces it;
- each table or chart as **one** chunk with markdown tables, starting with a one-sentence summary;
- a `[Source: Handbook 2025, Page N, <heading>]` line as the last line of every chunk.

If the result is not what you want, edit `prompt.py` (plain English rules) and try again. Changing the prompt automatically
invalidates the cache, so the pages are re-read.

### 5. Convert the whole document

```bash
python pdf_to_chunks.py pdfs/handbook-2025.pdf --title "Handbook 2025" --page-offset -2
python pdf_to_chunks.py pdfs/faq.pdf --title "Company FAQ"
```

- Output goes to `chunks/<pdf name>/0001.md, 0002.md, ...` in reading order.
- Finished pages are cached in `.cache/`. If a run stops (network error, no credit left), run the **same command** again and
  only the missing pages are read.
- The `--title` is what appears in every citation, so choose the wording you want users to see.
- Useful options: `--model` (default `claude-opus-5-5`; a cheaper model is faster but check the tables), `--workers`,
  `--dpi`, `--out`.

### 6. Check the chunks

```bash
python check_chunks.py chunks
```

It reports chunks without a source line, very short chunks (often stray headings), very long chunks, and chunks that end with a
colon (a list that may have been cut off at a page break). Then do a human check:

- **Spot-check numbers.** Open three or four table chunks next to the PDF and compare values. A vision model can misread a
  digit or copy a typo from the PDF; only a person can decide which is correct.
- **Fix by hand.** Chunks are plain files: edit a wrong value, delete a junk chunk, or paste together a paragraph that
  continues across two pages (keep the source line of the first). File numbers do not need to be contiguous.

### 7. Create the embeddings

```bash
python embed_chunks.py
```

This reads every `.md` file under `chunks/` and writes `embeddings/text-embedding-3-large.npz` (about 5 MB for 550 chunks).
Whenever you change any chunk, run it again; it re-embeds everything, which is cheap.

The chunks and the questions asked later **must use the same embedding model**. If you change `EMBED_MODEL`, use the same value
in the deployment.

### 8. Hand over to the deployment

Copy the two folders into the **docqa-aws** repository folder (both are git-ignored there):

```bash
cp -r chunks embeddings ../docqa-aws/
```

Then follow that repository's README to deploy. Its deploy script uploads `embeddings/text-embedding-3-large.npz` to the search
index.

### Updating your documents later

Re-run steps 5–7 for the changed PDFs, copy `chunks/` and `embeddings/` across again, and load them into the search index
(see the deploy repository). Loading overwrites chunks with the same file path but does not remove chunks that no longer exist,
so for a clean start delete the index first.

## Repository layout

| File | Purpose |
|---|---|
| `pdf_to_chunks.py` | PDF pages → markdown chunks with a vision model (parallel, cached, retried) |
| `prompt.py` | The plain-English extraction rules sent with every page. Edit to fit your documents |
| `check_chunks.py` | Sanity report on a chunks folder |
| `embed_chunks.py` | Chunks → one embeddings file |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Set ANTHROPIC_API_KEY first.` | Export the key in the same terminal window you run the script from. |
| `credit balance is too low` | Add credit in the Anthropic console, then re-run the same command. Finished pages are cached. |
| `failed after 3 attempts ... no JSON array` | The model replied with something other than JSON. Re-run; if one page keeps failing, try `--model` with a stronger model or simplify that page's rules in `prompt.py`. |
| A page produced no chunks | The model judged it empty (blank or decorative). Check the page; if it has content, re-run that page with `--pages N` after removing its cache file under `.cache/`. |
| Citations say the wrong page number | Set `--page-offset` (see step 3). |
| A table is split across chunks or a list is separated from its lead-in | Usually a page break. Merge the two chunk files by hand (step 6). |
| Numbers look wrong | Compare with the PDF and correct the chunk file; then re-run `embed_chunks.py`. |

## Notes

- Only the pages you convert are sent to the model providers. Do not process documents you are not allowed to send to them.
- This repository does not include any documents, and you are responsible for the rights to the ones you process.
- No license has been chosen yet; until one is added, all rights are reserved by the author.
