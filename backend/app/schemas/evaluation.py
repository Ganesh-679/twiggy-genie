from pydantic import BaseModel, ConfigDict, Field

from app.schemas.profile import (
    ProfileRequest,
    CityType
)


class EvaluationRequest(ProfileRequest):

    city: CityType

    budget: int = Field(
        default=500,
        gt=0,
        le=2147483647,
        strict=True
    )


class EvaluationResponse(BaseModel):

    model_config = ConfigDict(extra="forbid")

    token: str