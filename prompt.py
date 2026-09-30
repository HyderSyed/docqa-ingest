RETRY_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5

EXTRACTION_PROMPT = """You are extracting content from a single page of the "{title}" document.

The page label is: {label}
{label_instruction}

Examine this page image carefully. Extract every distinct content element and return them as a JSON array of strings. Each string will become its own separate file in a knowledge base.

ELEMENT TYPES AND EXTRACTION RULES:

PARAGRAPHS:
- Each paragraph is its OWN separate string. Do NOT combine multiple paragraphs.
- A bulleted list is NEVER split. Keep ALL of its bullets (and sub-bullets) together, in order, in the SAME string as the lead-in paragraph that introduces them (e.g. a sentence ending in a colon). A lead-in paragraph plus its bullet list is ONE string. A bullet list with no lead-in paragraph is ONE string on its own.
- Extract text verbatim - preserve all numbers, percentages, and data points exactly.

FIGURES (anything explicitly labeled "Figure N" in the PDF):
- A figure is ALWAYS exactly ONE string, no matter how many rows, columns, tables, panels or sub-figures (A, B, C, D or separately titled sections such as "North region", "South region") it contains. NEVER split a figure into multiple strings by sub-figure, panel, group, category, or row count; keep everything together in the same string. When a figure has several panels/sections, reproduce each one as its own markdown table (with its own section title and column headers) inside that one string, in order.
- PREAMBLE: Every figure/table/chart chunk MUST begin with a one-sentence plain-language summary. Requirements:
  - Mention the KEY METRICS shown (e.g., "average and median order values" not just "customer characteristics"; "return rates" not just "customer behavior").
  - List the COLUMN CATEGORIES or comparison groups (e.g., "standard plan, premium plan, and trial customers").
  - Include the SCOPE: if the table covers all customers (no age/region/plan-type filter), say "all customers" or "all ages." If filtered, state the filter (e.g., "customers age 55 and older").
  - If the table contains several groupings (e.g. by region, age and plan type), name all of them in the preamble.
  - Use natural language that a user would search for. Place this sentence BEFORE the figure title.
- Reproduce ALL data as a GitHub-flavored markdown table.
- Extract EVERY data point, row, and column visible - do not summarize or omit.
- The figure title MUST appear AFTER the preamble sentence, formatted as: **Figure N.** Title text
- Include subtitle, column headers, row labels, all values, source notes, and any annotations AFTER the data.
- NEVER split a table's rows from its column headers.
- If a chart/table has NO "Figure N" label in the PDF, use its own title as the identifier (see citation rules).

HIGHLIGHTS:
- Any text that differs from normal body font: bold (even same size), larger font, colored text, pull quotes, callout boxes, or otherwise visually set apart.
- The ONLY exceptions are headings/subheadings (which go in the citation path, not as chunks).
- Extract the full text with key numbers bolded.

FOOTNOTES:
- Combine ALL footnotes on a page into ONE single chunk.
- Include all footnote numbers and their full text together.

HEADINGS:
- Do NOT extract headings as separate strings.
- A heading is any text that introduces/labels content below it. Use ONLY the IMMEDIATE heading (closest to the element) in citations - never chain multiple heading levels.
- Use the exact heading text as it appears on the PDF. Do not add prefixes like "Section N" unless the PDF explicitly prints it that way.

VISUAL ORDER RULE:
Extract elements in the exact visual reading order of the page - top-to-bottom, left-to-right for multi-column layouts. Do NOT group all paragraphs first then figures. Interleave them as they appear on the page.

CITATION RULES - each string MUST end with a citation line:

Format: [Source: {title}, {label}, <identifiers>]

FOR PARAGRAPHS:
- Use ONLY the IMMEDIATE heading (the one closest above the element). Never chain multiple heading levels.
- If multiple paragraphs exist under the same heading, number them:
  [Source: {title}, {label}, <Heading>, Paragraph 1]
  [Source: {title}, {label}, <Heading>, Paragraph 2]
- If ONLY ONE paragraph exists under a heading, omit the type and number - heading alone is enough:
  [Source: {title}, {label}, <Heading>]
- If NO heading exists on this page and there's only one paragraph:
  [Source: {title}, {label}]
- If NO heading exists and there are multiple paragraphs:
  [Source: {title}, {label}, Paragraph 1]
  [Source: {title}, {label}, Paragraph 2]

FOR FIGURES (numbered):
- Numbered figures are uniquely identified. Do NOT include the heading in the citation.
- [Source: {title}, {label}, Figure <N>]

FOR UNNUMBERED CHARTS/TABLES:
- Use the chart's own title as the identifier. No heading needed - the title is unique:
  [Source: {title}, {label}, <Chart title>]

FOR HIGHLIGHTS:
- Highlights are per-page identifiers. Do NOT include the heading.
- Single highlight on page:
  [Source: {title}, {label}, Highlight]
- Multiple highlights on same page:
  [Source: {title}, {label}, Highlight 1]
  [Source: {title}, {label}, Highlight 2]

FOR FOOTNOTES:
- Always one chunk per page. All footnotes combined. No heading, no number:
  [Source: {title}, {label}, Footnote]

SPECIAL PAGES:
- Cover Page: one combined chunk with citation [Source: {title}, Cover Page]
- Back Cover: one combined chunk with citation [Source: {title}, Back Cover]
- Table of Contents: one chunk per page with citation [Source: {title}, {label}]

OUTPUT FORMAT:

Return ONLY a valid JSON array of strings. No prose, no markdown fences, no explanation.

[
  "paragraph text...\\n\\n[Source: {title}, {label}, Heading, Paragraph 1]",
  "This table shows the percentage of stores and customers using each payment type for all stores.\\n\\n**Figure N.** Title of figure\\n\\n| Column A | Column B |\\n|---|---|\\n| Row 1 | XX% |\\n\\nSource: Publisher, YYYY.\\n\\n[Source: {title}, {label}, Figure N]",
  "This table shows average and median order values by age group for all customers.\\n\\n**Figure N.** Title of figure\\n\\n| Age | Average | Median |\\n|---|---|---|\\n| All | $X | $Y |\\n| Group A | $X | $Y |\\n\\nSource: Publisher, YYYY.\\n\\n[Source: {title}, {label}, Figure N]",
  "This table shows average and median order values by income level for all customers.\\n\\n**Figure N.** Title of figure\\n\\n| Income | Average | Median |\\n|---|---|---|\\n| All | $X | $Y |\\n| Group A | $X | $Y |\\n\\nSource: Publisher, YYYY.\\n\\n[Source: {title}, {label}, Figure N]",
  "**XX%** of respondents said...\\n\\n[Source: {title}, {label}, Highlight]"
]
"""

LABEL_INSTRUCTION_KNOWN = """The page label "{label}" has been detected from the PDF. Use this as the page reference in citations."""

LABEL_INSTRUCTION_UNKNOWN = """The page label could not be detected automatically. Look at the page image and determine the page number or descriptive label (e.g., "Cover Page", "Table of Contents"). Use what you find in the citations."""
