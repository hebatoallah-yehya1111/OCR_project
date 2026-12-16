"""Prompt text. Kept in one place so it can be versioned and compared."""

PROMPT_VERSION = "v3"

PROMPT = """You are reading ONE photographed page from an old printed English book.
Return JSON that follows the given schema. Rules:

1. Transcribe exactly what is printed, with the normalisations in rule 2. Keep spelling,
   punctuation and numbers. Never invent, correct or modernise text or spelling: keep "Rotatory", "shews", "phlogiston" exactly as printed. If something is unreadable, write
   [illegible] and add a short note to "uncertain".
2. The old long s looks like an f without a full crossbar. ALWAYS write it as a normal "s".
   Example: the printed word "ſaline" must be written "saline", never "faline". A real letter f
   (with a full crossbar) stays f. Write fractions as one Unicode character or a plain pair
   of digits: 6½, ¼, 3/16. Never use LaTeX.
3. "blocks": all running text in reading order, one block per paragraph/heading/footnote.
   Types:
   - running_header: the line at the top of the page (title, or the single guide word such as
     "A C I D", "FLUOR"). Dictionary guide words at the top are ALWAYS running_header, also when set in
     spaced capitals such as "B U T T E R".
   - heading: a real section or chapter heading inside the page.
   - paragraph, footnote, caption (text attached to a drawing or table).
   - catchword: the single word at the bottom right that repeats the first word of the next page.
   - signature: printer's signature marks at the bottom such as "D d 2" or "B 3". These are NOT
     catchwords. A catchword and a signature can sit on the same line: output both.
   - other.
   The printed page number goes ONLY in "printed_page_number". Do not also add it as a block.
4. "tables": every table, price list, index or symbol table as columns and rows.
   Price lists: columns exactly ["item_no", "description", "price"], kind "price_list".
   Rows of dots between a description and its price are decoration: never transcribe them, not even
   as a full stop. Words printed in the price column such as "per set", "each" or a ditto mark stay
   in the price cell, on ONE line, with the price (example: "per set 4.50").
   A small grid printed inside a price list (sizes and prices) is its own table with kind "table",
   never a row of the price list.
   Keep every row. Every row must have the same number of cells as there are columns: never split
   one cell in two. Keep prices as printed. If a small table sits inside the text
   (for example a size/price grid), also put it in "tables", not in a paragraph.
   For other tables use the printed column headers.
5. "figures": every engraved drawing, one figure per drawing. A drawing made of several
   connected parts that share one number is ONE figure. If several groups of drawings each have their
   own printed label under a bracket, make one figure per label (2084a, 2084b, 2084c = three figures). "description" is one short sentence.
   "label" is the number printed under the drawing exactly as printed; use null only when no
   number is printed. If the drawing carries small numbers inside it (parts 1, 2, 3), the label
   is still the number printed under it, and the part numbers go in the description.
   "bbox" is [ymin, xmin, ymax, xmax] on a 0-1000 scale of the whole image and must include the
   whole drawing, with handles, tubes and stands.
6. "symbols": signs that are not letters (chemical, astronomical, or other marks), each with the
   word printed next to it. "sign" is a short description of the mark.
7. Ignore: book edges, shadows, stains, ink stamps and watermarks laid over the page.
8. If the page has no printed content, use page_type = blank and leave everything empty.
9. page_type: text | table | plate | price_list | index | symbols | blank | other
   (plate = mainly drawings).
"""

REPAIR_NOTE = """

Your previous answer could not be used: {error}
Answer again with valid JSON that follows the schema exactly, and nothing else."""
