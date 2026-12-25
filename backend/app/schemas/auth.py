from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator
)


class RegisterRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(
        min_length=2,
        max_length=150
    )

    email: EmailStr

    password: str = Field(
        min_length=12,
        max_length=128
    )

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value):

        value = value.strip()

        if len(value) < 2:
            raise ValueError("Invalid full name")

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):

        return value.lower()


class LoginRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):

        return value.lower()


class UserResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID
    full_name: str
    email: EmailStr | None
    is_active: bool


class TokenResponse(BaseModel):

    access_token: str
    token_type: str = "bearer"