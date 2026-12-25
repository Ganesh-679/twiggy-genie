from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class UserProfile(Base):

    __tablename__ = "user_profiles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True
    )

    diet: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(String(100)),
        default=list,
        nullable=False
    )

    budget: Mapped[int] = mapped_column(
        Integer,
        default=500,
        nullable=False
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="profile"
    )

    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'nonveg', 'jain', 'eggetarian')",
            name="ck_profile_diet"
        ),
        CheckConstraint(
            "budget > 0",
            name="ck_profile_budget"
        ),
    )