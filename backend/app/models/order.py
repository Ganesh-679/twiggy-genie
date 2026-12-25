from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    func
)

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Order(Base):

    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    confirmation_id: Mapped[UUID] = mapped_column(
        ForeignKey("order_confirmations.id"),
        unique=True,
        nullable=False
    )

    total_amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="PLACED",
        nullable=False,
        index=True
    )

    eta_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    delivery_address: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    __table_args__ = (

        CheckConstraint(
            "total_amount > 0",
            name="ck_order_total"
        ),

        CheckConstraint(
            "eta_minutes > 0",
            name="ck_order_eta"
        ),

        CheckConstraint(
            """
            status IN (
                'PLACED',
                'ACCEPTED',
                'PREPARING',
                'OUT_FOR_DELIVERY',
                'DELIVERED',
                'CANCELLED'
            )
            """,
            name="ck_order_status"
        ),
    )