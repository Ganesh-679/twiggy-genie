from app.core.rate_limit import check_rate_limit
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import delete

from app.core.dependencies import get_access_claims
from app.models import RevokedToken
import secrets

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)

from app.database.session import get_db
from app.models import User

from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    UserResponse,
    TokenResponse,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_rate_limit)]
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):

    hashed_password = hash_password(
        request.password
    )

    statement = (
        insert(User)
        .values(
            full_name=request.full_name,
            email=request.email,
            password_hash=hashed_password,
            is_active=True,
            is_eval_user=False
        )
        .on_conflict_do_nothing(
            index_elements=["email"]
        )
        .returning(User)
    )

    user = db.execute(statement).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    response = UserResponse.model_validate(user)

    db.commit()

    return response


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(check_rate_limit)]
)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):

    user = db.scalar(
        select(User).where(
            User.email == request.email,
            User.is_eval_user.is_(False)
        )
    )

    stored_hash = (
        user.password_hash
        if user is not None and user.password_hash
        else DUMMY_HASH
    )

    password_valid = verify_password(
        request.password,
        stored_hash
    )

    if (
        user is None
        or not password_valid
        or not user.is_active
    ):

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = create_access_token(user.id)

    return TokenResponse(
        access_token=token
    )


@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_account(
    current_user: User = Depends(get_current_user)
):

    return current_user
@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user),
    payload: dict = Depends(get_access_claims),
    db: Session = Depends(get_db)
):

    token_id = UUID(payload["jti"])

    expires_at = datetime.fromtimestamp(
        payload["exp"],
        tz=timezone.utc
    )

    db.execute(
        delete(RevokedToken).where(
            RevokedToken.expires_at
            <= datetime.now(timezone.utc)
        )
    )

    statement = (
        insert(RevokedToken)
        .values(
            jti=token_id,
            expires_at=expires_at
        )
        .on_conflict_do_nothing(
            index_elements=["jti"]
        )
    )

    db.execute(statement)

    db.commit()

    return {
        "message": "Logged out successfully"
    }