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


class CartItem(Base):

    __tablename__ = "cart_items"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        String(10),
        ForeignKey("dishes.id"),
        nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1
    )

    __table_args__ = (

        CheckConstraint(
            "quantity BETWEEN 1 AND 100",
            name="ck_cart_item_quantity"
        ),

        UniqueConstraint(
            "cart_id",
            "dish_id",
            name="uq_cart_dish"
        ),
    )