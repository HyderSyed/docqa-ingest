"""Instructions sent to the vision model for every PDF page. Edit this to suit your documents.

Only {title} and {label} are filled in (str.format), so do not add other curly braces.
"""

EXTRACTION_PROMPT = """You are converting ONE page of a document into chunks for a search index.

Document title: "{title}"
This page is labelled: {label}

Look at the page image and return every distinct piece of content as an element of a JSON array of strings. Each string
will be stored and searched on its own, so it must make sense without the rest of the page.

READING ORDER
- Follow the natural reading order (top to bottom, left to right across columns).
- Ignore running headers and footers, page numbers, and decorative elements.

TEXT
- One chunk per paragraph. Copy the text exactly; keep every number, unit and percentage as printed.
- A sentence that introduces a list (for example one ending in a colon) stays in the SAME chunk as the whole list.
  Never split a list across chunks.
- A boxed callout, pull quote or highlighted statement is its own chunk.
- Put all footnotes on the page into one chunk.

TABLES AND CHARTS
- A table or chart is ONE chunk, however large, together with its title, subtitle, notes and source line.
- Render tables as GitHub-flavoured markdown tables. If a figure contains several panels or stacked tables, keep them all in
  the same chunk, each as its own markdown table under its own panel title.
- For charts, write out the values that are printed on the chart or in its data table. If a value cannot be read, leave it
  out. Never estimate or guess a number.
- Begin each table or chart chunk with one plain sentence saying what it shows: the measure, the groups compared and the
  time period. Use the words a reader would search for.

SPECIAL PAGES
- Cover page, table of contents and back cover: one chunk each.
- If the page has no useful content, return an empty array [].

SOURCE LINE
- End EVERY chunk with a blank line and then exactly one line in this form:
  [Source: {title}, {label}, <nearest heading, or the figure/table title>]
- Leave out the last part (and its comma) if there is no heading or title.
- Never invent a heading or a label. Use the ones printed on the page.

OUTPUT
Return ONLY the JSON array of strings: no explanation and no markdown code fences. Escape newlines inside strings as \\n.
"""
