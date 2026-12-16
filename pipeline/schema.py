"""Output schema. Boxes are [ymin, xmin, ymax, xmax] on a 0-1000 scale."""
from typing import Literal
from pydantic import BaseModel, Field, field_validator

BlockType = Literal["running_header", "heading", "paragraph", "footnote",
                    "catchword", "signature", "caption", "other"]
PageType = Literal["text", "table", "plate", "price_list", "index",
                   "symbols", "blank", "other"]


class Block(BaseModel):
    type: BlockType
    text: str


class Table(BaseModel):
    title: str | None = None
    kind: Literal["table", "price_list", "index", "symbol_table"] = "table"
    columns: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)


class Figure(BaseModel):
    description: str
    label: str | None = None          # number printed under the drawing, exactly as printed
    bbox: list[float]                 # [ymin, xmin, ymax, xmax], 0-1000

    @field_validator("bbox")
    @classmethod
    def _four_numbers(cls, v):
        if len(v) != 4:
            raise ValueError("bbox must have exactly 4 numbers")
        return v


class Symbol(BaseModel):
    sign: str                         # short description of the sign, it is not a letter
    word: str                         # the word printed next to it


class PageExtraction(BaseModel):
    page_type: PageType
    printed_page_number: str | None = None
    blocks: list[Block] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    symbols: list[Symbol] = Field(default_factory=list)
    uncertain: list[str] = Field(default_factory=list)   # things the model could not read
