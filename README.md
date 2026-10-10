# docqa-ingest

Prepare your PDFs for the question-answering assistant in the companion repository **docqa-aws**:

1. **PDF → markdown chunks.** A Claude vision model reads each page image and returns self-contained chunks: paragraphs, lists
   together with the sentence that introduces them, whole figures and tables as markdown, highlights and footnotes. Each chunk is
   saved as one `.md` file and ends with a source line such as `[Source: My Report 2025, Page 12, Figure 7]`.
2. **Chunks → embeddings.** Every chunk is embedded with OpenAI `text-embedding-3-large` and saved to one file.

Everything here runs **on your own computer**. The only data that leaves it is the page images and chunk text sent to the two
model APIs. This repository contains no documents.

## How the two repositories fit together

```
 docqa-ingest  (this repo, runs on your computer)              docqa-aws  (deploys to AWS)

 PDFs ─► chunks/<doc>/*.md ─► embeddings/*.npz ───copy───►  chunks/ + embeddings/ ─► search index ─► chat page
```

This repo produces the two things the deployment needs; **docqa-aws** uploads them and serves the chat page. Clone both
**side by side**, in the same parent folder (replace `<owner>` with the GitHub account that owns them):

```bash
git clone https://github.com/<owner>/docqa-ingest.git
git clone https://github.com/<owner>/docqa-aws.git
```

The deployment expects exactly this inside its own folder, and [step 8](#8-hand-over-to-the-deployment) below creates it:

```
docqa-aws/
  chunks/<your document>/0001.md, 0002.md, ...     one markdown file per chunk
  embeddings/text-embedding-3-large.npz            vectors for every chunk
```

If you cloned either repo under a different name or folder, change the `../docqa-aws` paths in step 8 to match.

## What you need

- **Python 3.12** and a terminal (Git Bash or PowerShell on Windows).
- An **Anthropic API key** (reads the pages) and an **OpenAI API key** (creates the embeddings), each with some credit.
- Your **PDF files**. Text-based and scanned PDFs both work, because the model reads page *images*.

### Cost and time

The vision model is called **once per page**; the embedding step is cheap. A 100-page document means about 100 vision calls, so try
a few pages first and check your provider's pricing. Up to 10 pages are processed in parallel (`MAX_WORKERS` in
`pdf_processor.py`).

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

Keys live only in that terminal window. Never put them in a file that is committed.

### 2. Add your PDFs

Put them in a `pdfs/` folder (git-ignored):

```
pdfs/
  handbook-2025.pdf
  faq.pdf
```

### 3. Try a few pages first

Pick hard pages: a big table, a chart, a bulleted list, a page with footnotes.

```bash
python pdf_processor.py pdfs/handbook-2025.pdf --title "Handbook 2025" --pages 5,12
```

`--pages` uses the PDF viewer's page numbers (1 = first page of the file). `--title` is the name that appears in every citation,
so use the wording you want users to see. Without it, the title is made from the file name.

Open the files in `chunks/handbook-2025/` and check that:

- each paragraph is its own chunk, copied exactly;
- a list is in the **same** chunk as the sentence that introduces it;
- each figure or table is **one** chunk, with markdown tables, starting with a one-sentence summary;
- the last line of every chunk is a `[Source: ...]` line.

If it isn't what you want, edit the rules in `prompt.py` (plain English) and try again. Changing the prompt automatically
invalidates the cache, so the pages are read again.

**Page numbers in citations.** The script reads the page number printed on each page and uses it as the label (`Page 3`). Pages
between two numbered pages are counted from their neighbours. Pages with no printed number at the start or end of the document,
such as a cover, are labelled by the model from the page image (for example `Cover Page`).

### 4. Convert the whole document

```bash
python pdf_processor.py pdfs/handbook-2025.pdf --title "Handbook 2025"
python pdf_processor.py pdfs/faq.pdf --title "Company FAQ"
```

- Output goes to `chunks/<pdf name>/0001.md, 0002.md, ...` in reading order.
- Finished pages are cached in `chunks/.cache/`. If a run stops (network error, no credit left), run the **same command** again and
  only the missing pages are read.
- Run one PDF per command when you use `--title`, because the title applies to every PDF in that command.

### 5. Merge chunks that were split (no model calls)

```bash
python postprocess.py chunks/handbook-2025 chunks/faq
```

This joins a lead-in sentence to its bullet list when the list continues on the next page, and joins the panels of a numbered figure
if the model split them. It keeps the unmerged originals in `chunks_raw/` and renumbers the files. If you run
`pdf_processor.py` again for a document, delete `chunks_raw/<pdf name>/` first.

### 6. Check the chunks

```bash
python check_chunks.py chunks
```

It reports chunks without a source line, very short chunks (often stray headings), very long chunks, and chunks that end with a
colon (a list that may have been cut off). Then check by hand:

- **Spot-check numbers.** Compare three or four table chunks with the PDF. A vision model can misread a digit or copy a typo from
  the PDF; only a person can decide which is right.
- **Fix by hand.** Chunks are plain files: correct a value, delete a junk chunk, or paste together a paragraph that continues across
  two pages (keep the source line of the first). File numbers do not need to be contiguous.

### 7. Create the embeddings

```bash
python embed_chunks.py
```

It reads every `.md` file under `chunks/` and writes `embeddings/text-embedding-3-large.npz` (about 5 MB for 550 chunks). After you
change any chunk, run it again; it re-embeds everything, which is cheap.

Chunks and questions **must use the same embedding model**. If you change `EMBED_MODEL`, use the same value in the deployment.

### 8. Hand over to the deployment

Copy the finished chunk folders and the embeddings into the **docqa-aws** repository folder (both are git-ignored there):

```bash
mkdir -p ../docqa-aws/chunks
cp -r chunks/handbook-2025 chunks/faq ../docqa-aws/chunks/
cp -r embeddings ../docqa-aws/
```

Then follow that repository's README. Its deploy script uploads `embeddings/text-embedding-3-large.npz` to the search index.

### Updating your documents later

Re-run steps 4–7 for the changed PDFs, copy the folders across again, and load them into the search index (see the deployment
repository). Loading overwrites chunks with the same file path but does not remove chunks that no longer exist, so for a clean
start delete the index first.

## Repository layout

| File | Purpose |
|---|---|
| `pdf_processor.py` | PDF pages → markdown chunks with a vision model (parallel, cached, retried) |
| `prompt.py` | The extraction rules sent with every page. Edit to fit your documents |
| `postprocess.py` | Joins chunks that were split across a page break or figure panels (no model calls) |
| `check_chunks.py` | Sanity report on a chunks folder |
| `embed_chunks.py` | Chunks → one embeddings file |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Set ANTHROPIC_API_KEY first.` | Export the key in the same terminal window you run the script from. |
| `credit balance is too low` | Add credit in the Anthropic console, then re-run the same command. Finished pages are cached. |
| `Model call failed on page N ... after 3 attempts` | The message ends with the real cause (billing, rate limit, or a reply that was not valid JSON). Re-run; finished pages are cached. |
| Citations show `Page unknown` or the wrong page number | The printed page numbers could not be detected (for example they sit in the middle of the page). Check the log line `Label map built - unknown pages` and fix the labels in the chunk files, or edit `_extract_page_number` in `pdf_processor.py`. |
| A page produced no chunks | The model judged it empty. If it has content, delete that page's file in `chunks/.cache/...` and re-run. |
| A list is separated from its lead-in, or a figure is split | Run `postprocess.py` (step 5); if it persists, merge the chunk files by hand. |
| Numbers look wrong | Compare with the PDF, correct the chunk file, then re-run `embed_chunks.py`. |

Settings you may want to change live at the top of `pdf_processor.py`: `ANTHROPIC_MODEL`, `MAX_WORKERS`, and the output folder
(`CHUNKS_OUT` environment variable, default `chunks`).

## Notes

- Only the pages you convert are sent to the model providers. Do not process documents you are not allowed to send to them.
- You are responsible for having the rights to the documents you process.
- No license has been chosen yet; until one is added, all rights are reserved by the author.
