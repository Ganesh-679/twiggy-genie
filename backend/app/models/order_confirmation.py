from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    func
)

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OrderConfirmation(Base):

    __tablename__ = "order_confirmations"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.id"),
        nullable=False,
        index=True
    )

    cart_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    total_amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    snapshot: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False
    )

    requires_extra_confirmation: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    extra_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    used: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (

        CheckConstraint(
            "total_amount > 0",
            name="ck_confirmation_total"
        ),

        CheckConstraint(
            "cart_version > 0",
            name="ck_confirmation_version"
        ),

        CheckConstraint(
            "total_amount <= 2000 OR requires_extra_confirmation",
            name="ck_high_value_confirmation"
        ),

        CheckConstraint(
            "NOT used OR NOT requires_extra_confirmation "
            "OR extra_confirmed",
            name="ck_confirmation_before_use"
        ),
    )