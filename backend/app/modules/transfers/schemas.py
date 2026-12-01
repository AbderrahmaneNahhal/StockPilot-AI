from typing import Literal
from pydantic import Field
from app.core.domain import InputSchema

Kind = Literal["products", "customers", "suppliers", "initial_stock"]


class ImportOptions(InputSchema):
    mode: Literal["CREATE", "UPDATE"] = "CREATE"
    fields: list[str] = Field(default_factory=list, max_length=20)
    category_mapping: dict[str, str] = Field(default_factory=dict, max_length=200)
    brand_mapping: dict[str, str] = Field(default_factory=dict, max_length=200)
    create_taxonomies: bool = False


class ConfirmInput(InputSchema):
    confirmed: bool
    integrity: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")


class SupplierImportLink(InputSchema):
    supplier_code: str = Field(min_length=2, max_length=64)
    reference: str = Field(default="", max_length=120)
    designation: str = Field(default="", max_length=200)
    packaging_name: str | None = Field(default=None, max_length=80)
    price_packaging_name: str | None = Field(default=None, max_length=80)
    last_purchase_price: str | None = None
    currency: str = "MAD"
    minimum_order_quantity: str | None = None
    lead_time_days: int | None = None
    is_preferred: bool = False
