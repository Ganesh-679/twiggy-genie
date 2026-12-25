from app.core.rate_limit import check_rate_limit
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.database.session import get_db

from app.models import (
    User,
    UserProfile,
    Address,
    Restaurant
)

from app.schemas.evaluation import (
    EvaluationRequest,
    EvaluationResponse
)


router = APIRouter(
    prefix="/api/eval",
    tags=["Evaluation"]
)


def get_city_coordinates(
    db: Session,
    city: str
):

    statement = select(
        func.avg(Restaurant.lat),
        func.avg(Restaurant.lng)
    ).where(
        Restaurant.city == city
    )

    latitude, longitude = db.execute(
        statement
    ).one()

    if latitude is None or longitude is None:

        raise HTTPException(
            status_code=422,
            detail="City coordinates unavailable"
        )

    return float(latitude), float(longitude)


@router.post(
    "/token",
    response_model=EvaluationResponse,
    dependencies=[Depends(check_rate_limit)]
)
def create_evaluation_token(
    request: EvaluationRequest,
    response: Response,
    db: Session = Depends(get_db)
):

    latitude, longitude = get_city_coordinates(
        db,
        request.city
    )

    user = User(
        full_name="Evaluation User",
        email=None,
        password_hash=None,
        is_active=True,
        is_eval_user=True
    )

    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget
    )

    address = Address(
        user_id=user.id,
        address_line="Evaluation delivery location",
        city=request.city,
        latitude=latitude,
        longitude=longitude,
        is_default=True
    )

    db.add_all([profile, address])

    db.flush()

    token = create_access_token(user.id)

    db.commit()

    response.headers["Cache-Control"] = "no-store"

    return EvaluationResponse(
        token=token
    )