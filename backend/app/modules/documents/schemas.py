from datetime import date as CalendarDate
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.domain import InputSchema

DocumentType = Literal["INVOICE", "DELIVERY_NOTE"]
DocumentStatus = Literal["QUEUED", "PROCESSING", "REVIEW", "FAILED", "VALIDATED"]
TextValue = Annotated[str, StringConstraints(min_length=1, max_length=250, pattern=r"^[^\x00-\x1f\x7f]+$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Quantity = Annotated[Decimal, Field(max_digits=15, decimal_places=6)]
Money = Annotated[Decimal, Field(max_digits=16, decimal_places=4)]
Rate = Annotated[Decimal, Field(max_digits=7, decimal_places=4)]
MAX_LINES = 400


class HeaderValues(InputSchema):
    document_type: DocumentType | None = None
    supplier: TextValue | None = None
    number: TextValue | None = None
    date: CalendarDate | None = None
    currency: Currency | None = None
    total_excl_tax: Money | None = None
    tax: Money | None = None
    total_incl_tax: Money | None = None


class LineValues(InputSchema):
    reference: TextValue | None = None
    description: TextValue | None = None
    quantity: Quantity | None = None
    packaging: TextValue | None = None
    unit_price: Money | None = None
    discount: Rate | None = None
    amount: Money | None = None


class ReviewValues(InputSchema):
    header: HeaderValues
    lines: list[LineValues] = Field(max_length=MAX_LINES)
    source_lines: list[Annotated[int, Field(ge=0, lt=MAX_LINES)] | None] = Field(max_length=MAX_LINES)

    @model_validator(mode="after")
    def unique_sources(self):
        sources = [source for source in self.source_lines if source is not None]
        if len(self.lines) != len(self.source_lines) or len(set(sources)) != len(sources):
            raise ValueError("Chaque ligne doit conserver une source distincte ou être ajoutée manuellement.")
        return self


class ReviewInput(ReviewValues):
    version: int = Field(ge=1)


class ValidateInput(InputSchema):
    version: int = Field(ge=1)
    acknowledge_issues: bool = False


Box = tuple[float, float, float, float]
Engine = Literal["pdfium", "tesseract"]


class Evidence(BaseModel):
    page: int
    text: str
    box: Box | None = None
    engine: Engine
    confidence: float | None = None


class ExtractedField(BaseModel):
    state: Literal["FOUND", "AMBIGUOUS", "MISSING"] = "MISSING"
    raw: str | None = None
    value: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class PageInfo(BaseModel):
    page: int
    engine: Engine
    width: int
    height: int
    seconds: float


class Extraction(BaseModel):
    header: dict[str, ExtractedField]
    lines: list[dict[str, ExtractedField]]
    pages: list[PageInfo]
    truncated: bool = False

    def values(self) -> ReviewValues:
        return ReviewValues(
            header=HeaderValues(**{key: field.value for key, field in self.header.items()}),
            lines=[LineValues(**{key: field.value for key, field in line.items()}) for line in self.lines],
            source_lines=list(range(len(self.lines))),
        )
