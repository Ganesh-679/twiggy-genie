from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.dish import Dish


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(150), nullable=False, index=True
    )

    city: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )

    cuisine: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )

    description: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    lat: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    lng: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    rating: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    open_hours: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    is_open: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )

    price_band: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    dishes: Mapped[list["Dish"]] = relationship(
        "Dish",
        back_populates="restaurant"
    )

    __table_args__ = (
        CheckConstraint(
            "rating BETWEEN 0 AND 5",
            name="ck_restaurant_rating"
        ),
        CheckConstraint(
            "price_band BETWEEN 1 AND 4",
            name="ck_restaurant_price_band"
        ),
        CheckConstraint(
            "lat BETWEEN -90 AND 90",
            name="ck_restaurant_latitude"
        ),
        CheckConstraint(
            "lng BETWEEN -180 AND 180",
            name="ck_restaurant_longitude"
        ),
    )