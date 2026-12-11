"""Owner-scoped reads for repositories whose callers have established authorization."""

from dataclasses import dataclass
from datetime import datetime
from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import Select, select, tuple_
from sqlalchemy.orm import Session

from app.models.base import Owned

Model = TypeVar("Model", bound=Owned)


@dataclass(frozen=True)
class PageCursor:
    created_at: datetime
    id: UUID

    def __post_init__(self) -> None:
        if self.created_at.utcoffset() is None:
            raise ValueError("Cursor time must be timezone-aware")


@dataclass(frozen=True)
class Page(Generic[Model]):
    items: tuple[Model, ...]
    next_cursor: PageCursor | None


class OwnedRepository(Generic[Model]):
    def __init__(self, session: Session, model: type[Model], owner_id: UUID) -> None:
        if not issubclass(model, Owned) or not isinstance(owner_id, UUID):
            raise ValueError("A mapped owner-scoped model and owner UUID are required")
        self.session = session
        self.model = model
        self.owner_id = owner_id

    def _query(self, include_deleted: bool) -> Select[tuple[Model]]:
        query = select(self.model).where(self.model.owner_id == self.owner_id)
        deleted_at = getattr(self.model, "deleted_at", None)
        if deleted_at is not None and not include_deleted:
            query = query.where(deleted_at.is_(None))
        return query

    def get(self, object_id: UUID, *, include_deleted: bool = False) -> Model | None:
        return self.session.scalar(self._query(include_deleted).where(self.model.id == object_id))

    def page(
        self, *, limit: int = 25, after: PageCursor | None = None, include_deleted: bool = False,
    ) -> Page[Model]:
        if not 1 <= limit <= 100:
            raise ValueError("Page size must be between 1 and 100")

        query = self._query(include_deleted)
        if after is not None:
            query = query.where(tuple_(self.model.created_at, self.model.id) < (after.created_at, after.id))
        rows = self.session.scalars(
            query.order_by(self.model.created_at.desc(), self.model.id.desc()).limit(limit + 1)
        ).all()
        items = tuple(rows[:limit])
        cursor = PageCursor(items[-1].created_at, items[-1].id) if len(rows) > limit else None
        return Page(items, cursor)
