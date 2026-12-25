from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db

from app.models import (
    User,
    UserProfile,
    Address
)

from app.schemas.profile import (
    ProfileRequest,
    ProfileResponse,
    AddressRequest,
    AddressResponse
)


router = APIRouter(
    prefix="/api/profile",
    tags=["User Profile"]
)


@router.get(
    "",
    response_model=ProfileResponse
)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    profile = db.get(
        UserProfile,
        current_user.id
    )

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Profile not created yet"
        )

    return profile


@router.put(
    "",
    response_model=ProfileResponse
)
def save_profile(
    request: ProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    db.execute(
        select(User.id)
        .where(User.id == current_user.id)
        .with_for_update()
    )

    profile = db.get(
        UserProfile,
        current_user.id
    )

    if profile is None:

        profile = UserProfile(
            user_id=current_user.id
        )

        db.add(profile)

    profile.diet = request.diet
    profile.allergens = request.allergens
    profile.budget = request.budget

    db.flush()

    response = ProfileResponse.model_validate(
        profile
    )

    db.commit()

    return response


@router.get(
    "/address",
    response_model=AddressResponse
)
def get_address(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    address = db.scalar(
        select(Address).where(
            Address.user_id == current_user.id,
            Address.is_default.is_(True)
        )
    )

    if address is None:
        raise HTTPException(
            status_code=404,
            detail="Delivery address not found"
        )

    return address


@router.put(
    "/address",
    response_model=AddressResponse
)
def save_address(
    request: AddressRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    db.execute(
        select(User.id)
        .where(User.id == current_user.id)
        .with_for_update()
    )

    address = db.scalar(
        select(Address).where(
            Address.user_id == current_user.id,
            Address.is_default.is_(True)
        )
    )

    if address is None:

        address = Address(
            user_id=current_user.id,
            is_default=True
        )

        db.add(address)

    address.address_line = request.address_line
    address.city = request.city
    address.latitude = request.latitude
    address.longitude = request.longitude

    db.flush()

    response = AddressResponse.model_validate(
        address
    )

    db.commit()

    return response