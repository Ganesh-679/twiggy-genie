from uuid import UUID, uuid4

from sqlalchemy import (
    ForeignKey,
    Integer,
    String,
    CheckConstraint,
    UniqueConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OrderItem(Base):

    __tablename__ = "order_items"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )

    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        String(10),
        ForeignKey("dishes.id"),
        nullable=False
    )

    restaurant_id: Mapped[str] = mapped_column(
        String(10),
        ForeignKey("restaurants.id"),
        nullable=False
    )

    dish_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    restaurant_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    unit_price: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    __table_args__ = (

        CheckConstraint(
            "unit_price > 0",
            name="ck_order_item_price"
        ),

        CheckConstraint(
            "quantity BETWEEN 1 AND 100",
            name="ck_order_item_quantity"
        ),

        UniqueConstraint(
            "order_id",
            "dish_id",
            name="uq_order_dish"
        ),
    )