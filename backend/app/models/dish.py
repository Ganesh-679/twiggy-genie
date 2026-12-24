from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.restaurant import Restaurant


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        String(10),
        ForeignKey("restaurants.id"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(150), nullable=False, index=True
    )

    veg_type: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )

    jain_friendly: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )

    spice_level: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(String(100)),
        nullable=False,
        default=list
    )

    price: Mapped[int] = mapped_column(
        Integer, nullable=False, index=True
    )

    prep_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    rating: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    restaurant: Mapped["Restaurant"] = relationship(
        "Restaurant",
        back_populates="dishes"
    )

    __table_args__ = (
        CheckConstraint(
            "price > 0",
            name="ck_dish_price"
        ),
        CheckConstraint(
            "rating BETWEEN 0 AND 5",
            name="ck_dish_rating"
        ),
        CheckConstraint(
            "spice_level BETWEEN 0 AND 5",
            name="ck_dish_spice_level"
        ),
        CheckConstraint(
            "prep_minutes > 0",
            name="ck_dish_prep_minutes"
        ),
        CheckConstraint(
            "veg_type IN ('veg', 'nonveg', 'egg')",
            name="ck_dish_veg_type"
        ),
    )