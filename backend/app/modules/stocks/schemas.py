from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import Field, model_validator
from app.core.domain import InputSchema

Quantity = Annotated[
    Decimal,
    Field(ge=0, le=Decimal("999999999999"), max_digits=18, decimal_places=6, allow_inf_nan=False),
]
Positive = Annotated[
    Decimal,
    Field(gt=0, le=Decimal("999999999999"), max_digits=18, decimal_places=6, allow_inf_nan=False),
]
State = Literal["SALEABLE", "DAMAGED", "QUARANTINE"]


class LocationInput(InputSchema):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z0-9][A-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=150)
    type: Literal["WAREHOUSE", "VEHICLE"]
    address: str = Field("", max_length=500)
    description: str = Field("", max_length=1000)
    vehicle_plate: str = Field("", max_length=40)
    responsible_id: UUID | None = None
    sales_agent_id: UUID | None = None
    is_active: bool = True


class OperationLine(InputSchema):
    reason: str = Field("", max_length=1000)
    product_id: UUID
    packaging_id: UUID
    quantity: Positive
    state: State = "SALEABLE"
    factor: Positive
    packaging_version: int = Field(ge=1)


class OperationInput(InputSchema):
    idempotency_key: UUID
    type: Literal[
        "INITIAL_STOCK",
        "STOCK_IN",
        "STOCK_OUT",
        "TRANSFER",
        "DAMAGE",
        "QUARANTINE",
        "RECOVERY",
        "DISPOSAL",
    ]
    source_id: UUID | None = None
    destination_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=1000)
    document_reference: str = Field("", max_length=150)
    supplier_id: UUID | None = None
    lines: list[OperationLine] = Field(min_length=1, max_length=10000)
    confirmed: Literal[True]


class ReservationInput(InputSchema):
    idempotency_key: UUID
    product_id: UUID
    location_id: UUID
    packaging_id: UUID
    quantity: Positive
    factor: Positive
    packaging_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=1000)
    external_reference: str = Field("", max_length=150)
    customer_id: UUID | None = None
    expires_at: datetime | None = None


class ReleaseInput(InputSchema):
    idempotency_key: UUID
    quantity: Positive | None = None
    reason: str = Field(min_length=3, max_length=1000)


class ReasonInput(InputSchema):
    reason: str = Field(min_length=3, max_length=1000)


class ReverseInput(ReasonInput):
    idempotency_key: UUID
    confirmed: Literal[True]


class InventoryInput(ReasonInput):
    location_id: UUID
    product_ids: list[UUID] = Field(default_factory=list, max_length=10000)
    category_id: UUID | None = None


class CountInput(ReasonInput):
    saleable: Quantity
    damaged: Quantity
    quarantine: Quantity


class ThresholdInput(InputSchema):
    product_id: UUID
    location_id: UUID | None = None
    minimum: Quantity
    target: Quantity | None = None

    @model_validator(mode="after")
    def valid_target(self):
        if self.target is not None and self.target < self.minimum:
            raise ValueError("La cible doit être supérieure ou égale au minimum.")
        return self
