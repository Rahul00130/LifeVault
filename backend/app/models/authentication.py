from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuthState(Base):
    __tablename__ = "auth_state"
    __table_args__ = (
        CheckConstraint("(pending_totp IS NULL) = (pending_until IS NULL)", name="pending_pair"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("lifevault.users.id", ondelete="CASCADE"), primary_key=True)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notice_version: Mapped[str] = mapped_column(String(24))
    pending_totp: Mapped[bytes | None] = mapped_column(LargeBinary)
    pending_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_totp_step: Mapped[int | None] = mapped_column(BigInteger)


class AuthRateBucket(Base):
    __tablename__ = "auth_rate_buckets"
    __table_args__ = (
        CheckConstraint("octet_length(bucket) = 32", name="bucket_length"),
        CheckConstraint("attempts > 0", name="positive_attempts"),
    )

    bucket: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer)
