from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.services.search import search_food


router = APIRouter(
    prefix="/api",
    tags=["Food Discovery"]
)


@router.get("/search")
def search(
    query: str | None = Query(None, max_length=100),
    cuisine: str | None = Query(None, max_length=100),
    max_price: int | None = Query(None, gt=0),
    min_rating: float = Query(0, ge=0, le=5),
    max_eta: int | None = Query(None, gt=0),
    min_spice: int = Query(0, ge=0, le=5),
    max_spice: int = Query(5, ge=0, le=5),
    veg_only: bool = False,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        return search_food(
            db=db,
            user_id=current_user.id,
            query=query,
            cuisine=cuisine,
            max_price=max_price,
            min_rating=min_rating,
            max_eta=max_eta,
            min_spice=min_spice,
            max_spice=max_spice,
            veg_only=veg_only,
            limit=limit,
            offset=offset
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        ) from error