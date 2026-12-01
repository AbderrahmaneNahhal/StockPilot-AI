from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.core.domain import InputSchema


class ContactFields(InputSchema):
    name: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    whatsapp: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=1000)
    city: str = Field(default="", max_length=120)
    classification: str = Field(default="", max_length=80)
    tax_identifier: str = Field(default="", max_length=120)
    ice: str = Field(default="", max_length=120)
    internal_notes: str = Field(default="", max_length=5000)
    is_active: bool = True
    version: int | None = Field(default=None, ge=1)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        import re

        if value and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Adresse e-mail invalide.")
        return value


class CustomerFields(ContactFields):
    customer_type: Literal["INDIVIDUAL", "PROFESSIONAL"] = "PROFESSIONAL"
    user_id: UUID | None = None
    payment_methods: list[str] = Field(default_factory=list, max_length=10)
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    payment_days: int | None = Field(default=None, ge=0, le=3650)
    currency: str = Field(default="MAD", pattern=r"^[A-Z]{3}$")
    commercial_notes: str = Field(default="", max_length=5000)

    @field_validator("payment_methods")
    @classmethod
    def bounded_methods(cls, value):
        if any(not item.strip() or len(item) > 50 for item in value):
            raise ValueError("Libellé de paiement limité à 50 caractères.")
        return list(dict.fromkeys(item.strip() for item in value))


class SupplierFields(ContactFields):
    country: str = Field(default="Maroc", max_length=120)


class CustomerCreate(CustomerFields):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z0-9][A-Z0-9_-]+$")


class SupplierCreate(SupplierFields):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z0-9][A-Z0-9_-]+$")


class CustomerRead(CustomerFields):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    created_at: datetime
    updated_at: datetime


class SupplierRead(SupplierFields):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    created_at: datetime
    updated_at: datetime


class CustomerSalesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    name: str
    customer_type: str
    contact_name: str
    phone: str
    whatsapp: str
    email: str
    address: str
    city: str
    classification: str
    is_active: bool


class AssociationInput(InputSchema):
    supplier_id: UUID
    reference: str = Field(default="", max_length=120)
    designation: str = Field(default="", max_length=200)
    packaging_id: UUID | None = None
    last_purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    price_packaging_id: UUID | None = None
    currency: str = Field(default="MAD", pattern=r"^[A-Z]{3}$")
    minimum_order_quantity: Decimal | None = Field(
        default=None, gt=0, max_digits=16, decimal_places=6
    )
    lead_time_days: int | None = Field(default=None, ge=0, le=3650)
    is_preferred: bool = False
    is_active: bool = True
    version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def units_required(self):
        if self.last_purchase_price is not None and not self.price_packaging_id:
            raise ValueError("Le prix doit préciser son conditionnement.")
        if self.minimum_order_quantity is not None and not self.packaging_id:
            raise ValueError("Le minimum de commande doit préciser son conditionnement.")
        return self


class AssociationRead(AssociationInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    product_id: UUID
    created_at: datetime
    updated_at: datetime
    supplier_name: str
    supplier_code: str
