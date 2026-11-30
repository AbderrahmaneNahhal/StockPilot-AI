from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.domain import InputSchema, normalize_name


class TaxonomyInput(InputSchema):
    name: str = Field(min_length=2, max_length=120)
    is_active: bool = True


class TaxonomyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    is_active: bool


class BarcodeInput(InputSchema):
    value: str = Field(min_length=1, max_length=48)
    format: Literal["CODE128", "EAN13", "EAN8", "UPCA", "ITF14"] = "CODE128"

    @model_validator(mode="after")
    def validate_code(self):
        if self.value.upper().startswith("SP-"):
            raise ValueError("Le préfixe SP- est réservé aux codes internes.")
        if any(ord(char) < 32 or ord(char) > 126 for char in self.value):
            raise ValueError("Code 128 : caractères ASCII imprimables uniquement.")
        lengths = {"EAN13": 13, "EAN8": 8, "UPCA": 12, "ITF14": 14}
        if self.format in lengths:
            if (
                not self.value.isascii()
                or not self.value.isdigit()
                or len(self.value) != lengths[self.format]
            ):
                raise ValueError("Longueur ou caractères incorrects pour ce format.")
            weighted = sum(
                int(char) * (3 if index % 2 == 0 else 1)
                for index, char in enumerate(reversed(self.value[:-1]))
            )
            if (10 - weighted % 10) % 10 != int(self.value[-1]):
                raise ValueError("Clé de contrôle du code-barres incorrecte.")
        return self


class BarcodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    value: str
    kind: str
    format: str


class PackagingInput(InputSchema):
    id: UUID | None = None
    name: str = Field(min_length=2, max_length=80)
    unit: Literal["BOX", "CARTON", "PACK", "REAM", "OTHER"]
    factor: Decimal = Field(gt=0, le=1000000000, max_digits=16, decimal_places=6)
    is_reference: bool = False
    is_saleable: bool = True
    is_active: bool = True
    manufacturer_barcodes: list[BarcodeInput] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def reference_is_one(self):
        if self.is_reference and (self.factor != 1 or not self.is_active):
            raise ValueError("La référence doit être active et son facteur égal à 1.")
        return self


class PackagingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    unit: str
    factor: Decimal
    is_reference: bool
    is_saleable: bool
    is_active: bool
    version: int
    barcodes: list[BarcodeRead]


class ProductFields(InputSchema):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    category_id: UUID
    brand_id: UUID | None = None
    supplier_reference: str | None = Field(default=None, max_length=120)
    characteristics: dict[str, str] = Field(default_factory=dict, max_length=20)
    pieces_per_box: int | None = Field(default=None, gt=0, le=1000000)
    is_active: bool = True
    packagings: list[PackagingInput] = Field(min_length=1, max_length=12)

    @field_validator("characteristics")
    @classmethod
    def bounded_characteristics(cls, value: dict[str, str]) -> dict[str, str]:
        if any(not key.strip() or len(key) > 60 or len(item) > 200 for key, item in value.items()):
            raise ValueError("Caractéristique : clé de 1 à 60 caractères, valeur de 200 maximum.")
        return value

    @field_validator("packagings")
    @classmethod
    def unique_reference(cls, value: list[PackagingInput]) -> list[PackagingInput]:
        if sum(item.is_reference for item in value) != 1:
            raise ValueError("Un seul conditionnement de référence est obligatoire.")
        if len({normalize_name(item.name) for item in value}) != len(value):
            raise ValueError("Les noms de conditionnement doivent être distincts.")
        return value


class ProductCreate(ProductFields):
    sku: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z0-9][A-Z0-9_\x2D]{1,63}$")

    @field_validator("sku", mode="before")
    @classmethod
    def canonical_sku(cls, value):
        return value.strip().upper() if isinstance(value, str) else value


class ProductUpdate(ProductFields):
    pass


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sku: str
    name: str
    description: str
    category: TaxonomyRead
    brand: TaxonomyRead | None
    category_id: UUID
    brand_id: UUID | None
    supplier_reference: str | None
    characteristics: dict[str, str]
    pieces_per_box: int | None
    is_active: bool
    is_demo: bool
    has_image: bool
    packagings: list[PackagingRead]
    created_at: datetime
    updated_at: datetime


class ConversionLine(InputSchema):
    packaging_id: UUID
    quantity: int = Field(gt=0, le=1000000000)


class ConversionInput(InputSchema):
    lines: list[ConversionLine] = Field(min_length=1, max_length=12)


class LabelInput(InputSchema):
    barcode_ids: list[UUID] = Field(min_length=1, max_length=100)
    copies: int = Field(default=1, ge=1, le=20)
    layout: Literal["A4", "THERMAL_80X45", "THERMAL_100X50"] = "A4"

    @model_validator(mode="after")
    def bounded_batch(self):
        if len(self.barcode_ids) * self.copies > 100:
            raise ValueError("Maximum 100 étiquettes par impression.")
        return self
