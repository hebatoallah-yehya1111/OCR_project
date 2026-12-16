"""Prompt text. Kept in one place so it can be versioned and compared."""

PROMPT_VERSION = "v1"

PROMPT = """You are reading ONE photographed page from an old printed English book.
Return JSON that follows the given schema. Rules:

1. Transcribe exactly what is printed. Keep original spelling, punctuation and numbers.
   Never invent or "fix" text. If something is unreadable, write [illegible] in its place
   and add a short note to "uncertain".
2. "blocks": all running text in reading order, one block per paragraph/heading/footnote.
   Types: running_header (repeated title line at top), heading, paragraph, footnote,
   catchword (the single word at the bottom that repeats the next page's first word),
   caption (text attached to a drawing or table), other.
   Put the printed page number in "printed_page_number", not in blocks.
3. "tables": every table, price list, index or symbol table as columns and rows.
   Price lists: columns like item_no, description, price. Keep every row, one string per cell.
   Use kind = table | price_list | index | symbol_table.
4. "figures": every engraved drawing. "description" is one short sentence.
   "label" is the number printed under it exactly as printed (null if none).
   "bbox" is [ymin, xmin, ymax, xmax] on a 0-1000 scale relative to the whole image.
5. "symbols": signs that are not letters (chemical, astronomical, or other marks), each with
   the word printed next to it. "sign" is a short description of the mark.
6. Ignore: book edges, shadows, stains, ink stamps and watermarks laid over the page.
7. If the page has no printed content, use page_type = blank and leave everything empty.
8. page_type: text | table | plate | price_list | index | symbols | blank | other
   (plate = mainly drawings).
"""

REPAIR_NOTE = """

Your previous answer could not be used: {error}
Answer again with valid JSON that follows the schema exactly, and nothing else."""
