from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)


DietType = Literal[
    "veg",
    "nonveg",
    "jain",
    "eggetarian"
]


AllergenType = Literal[
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut"
]


CityType = Literal[
    "Hyderabad",
    "Bengaluru",
    "Mumbai",
    "Delhi",
    "Chennai",
    "Pune"
]


class ProfileRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    diet: DietType

    allergens: list[AllergenType]

    budget: int = Field(
        gt=0,
        strict=True
    )

    @field_validator("allergens")
    @classmethod
    def remove_duplicates(cls, values):

        return sorted(set(values))


class ProfileResponse(ProfileRequest):

    model_config = ConfigDict(
        from_attributes=True
    )

    user_id: UUID


class AddressRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    address_line: str = Field(
        min_length=3,
        max_length=500
    )

    city: CityType

    latitude: float = Field(
        ge=-90,
        le=90
    )

    longitude: float = Field(
        ge=-180,
        le=180
    )


class AddressResponse(AddressRequest):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID
    user_id: UUID
    is_default: bool