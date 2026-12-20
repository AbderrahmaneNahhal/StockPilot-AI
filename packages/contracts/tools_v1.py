"""Private read-only business tools, independent of either application."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from packages.contracts.v1 import Contract

TOOL_PATH = "/internal/v1/tools/read"
Capability = Literal["catalog.resolve.read", "catalog.packaging.read", "stock.available.read"]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=30, decimal_places=6, allow_inf_nan=False)]


class ToolRequest(Contract):
    contract_version: Literal["tools.v1"] = "tools.v1"
    request_id: UUID


class Resolve(ToolRequest):
    operation: Literal["catalog.resolve.read"] = "catalog.resolve.read"
    reference: str | None = Field(default=None, min_length=1, max_length=80)
    label: str = Field(default="", max_length=200)
    packaging: str | None = Field(default=None, min_length=1, max_length=80)

    @model_validator(mode="after")
    def check_identifier(self):
        if not (self.reference or self.label):
            raise ValueError("Une référence ou un libellé est requis.")
        return self


class Offer(ToolRequest):
    operation: Literal["product.offer.read"] = "product.offer.read"
    product_id: UUID
    packaging_id: UUID | None = None
    location_id: UUID | None = None


class Discover(ToolRequest):
    operation: Literal["product.context.read"] = "product.context.read"
    product_id: UUID
    packaging: bool = False
    stock: bool = False
    pack_unit: Literal["CARTON", "BOX", "PACK", "REAM", "OTHER"] | None = None

    @model_validator(mode="after")
    def check_topics(self):
        if not (self.packaging or self.stock):
            raise ValueError("No context requested")
        return self


ToolCall = Annotated[Resolve | Offer | Discover, Field(discriminator="operation")]


class VisibleOption(Contract):
    id: UUID
    label: str = Field(min_length=1, max_length=200)
    reference: str | None = Field(default=None, max_length=80)


class ContextOptions(Contract):
    packagings: tuple[VisibleOption, ...] = Field(default=(), max_length=16)
    locations: tuple[VisibleOption, ...] = Field(default=(), max_length=16)


class Resolution(Contract):
    status: Literal["unique", "ambiguous", "unavailable"]
    options: tuple[VisibleOption, ...] = Field(default=(), max_length=8)

    @model_validator(mode="after")
    def check_options(self):
        if self.status == "unique" and len(self.options) != 1 or self.status == "unavailable" and self.options:
            raise ValueError("Options incohérentes avec la résolution.")
        if self.status == "ambiguous" and not self.options:
            raise ValueError("Une clarification exige des options visibles.")
        return self


class FactEvidence(Contract):
    evidence_id: UUID
    snapshot_id: UUID
    source: Literal["business"] = "business"
    revision: str = Field(min_length=1, max_length=100)
    observed_at: AwareDatetime
    amount: Quantity
    unit: str = Field(min_length=1, max_length=80)


class Packaging(Contract):
    packaging_id: UUID
    unit: str = Field(min_length=1, max_length=20)
    units_per_pack: FactEvidence


class AvailableStock(Contract):
    location_id: UUID
    quantity: FactEvidence
    whole_packs: int | None = Field(default=None, ge=0)
    remainder: Quantity | None = None

    @model_validator(mode="after")
    def check_conversion(self):
        if (self.whole_packs is None) != (self.remainder is None):
            raise ValueError("Conversion incomplète.")
        return self


class OfferResult(Contract):
    snapshot_id: UUID
    observed_at: AwareDatetime
    packaging_status: Literal["available", "unavailable"]
    stock_status: Literal["available", "unavailable"]
    packaging: Packaging | None = None
    stock: AvailableStock | None = None

    @model_validator(mode="after")
    def check_visibility(self):
        if (self.packaging_status == "available") != bool(self.packaging):
            raise ValueError("État du conditionnement incohérent.")
        if (self.stock_status == "available") != bool(self.stock):
            raise ValueError("État du stock incohérent.")
        if self.stock and self.stock.whole_packs is not None and not self.packaging:
            raise ValueError("Conversion sans droit au conditionnement.")
        for fact in (self.packaging and self.packaging.units_per_pack, self.stock and self.stock.quantity):
            if fact and (fact.snapshot_id != self.snapshot_id or fact.observed_at != self.observed_at):
                raise ValueError("Preuve en dehors du snapshot.")
        return self
