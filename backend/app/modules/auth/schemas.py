from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

from app.core.domain import InputSchema

Role = Literal["ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=120,
        pattern=r"^[a-zA-Z0-9_.@+\-]+$",
    ),
]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class AuthInput(InputSchema):
    # Le nettoyage des libellés ne doit jamais modifier un mot de passe.
    model_config = ConfigDict(str_strip_whitespace=False)

    @field_validator("password", "new_password", check_fields=False)
    @classmethod
    def nonblank_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Le mot de passe ne peut pas contenir uniquement des espaces.")
        return value


class LoginInput(AuthInput):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=128)


class UserCreate(AuthInput):
    username: Username
    display_name: DisplayName
    password: SecretStr = Field(min_length=12, max_length=128)
    role: Role
    is_active: bool = True


class UserUpdate(AuthInput):
    display_name: DisplayName | None = None
    role: Role | None = None
    is_active: bool | None = None
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)


class ProfileUpdate(InputSchema):
    display_name: str = Field(min_length=2, max_length=120)


class PasswordUpdate(AuthInput):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=12, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    display_name: str
    role: Role
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    csrf_token: str
    user: UserRead
