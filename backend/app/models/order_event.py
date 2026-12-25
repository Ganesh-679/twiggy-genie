from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OrderEvent(Base):

    __tablename__ = "order_events"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )

    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (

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
            name="ck_order_event_status"
        ),
    )