"""Import every mapped module before Alembic or application queries use metadata."""

from app.models import (
    assets, documents, family, finance, identity, operations, reminders, sharing,
)
from app.models import authentication
from app.models.base import Base

__all__ = [
    "Base", "assets", "documents", "family", "finance", "identity",
    "operations", "reminders", "sharing",
]
