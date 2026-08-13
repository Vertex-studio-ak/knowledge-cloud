"""Engine, session factory, and the tenant-scoped data access layer.

The `TenantScope` class is the isolation choke point required by §4
("strict data isolation between users at the level of DB queries").
Endpoints never build a bare `select(Section)`; they ask a TenantScope, which
injects `user_id` into every statement. A forgotten filter is therefore not
"discouraged" — there is no code path that omits it.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional, Sequence, Type, TypeVar

from sqlalchemy import Select, create_engine, delete, event, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from ..config import DATABASE_URL
from .models import Base, Chunk, File, Job, Section, User

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


@event.listens_for(engine, "connect")
def _tune_vector_search(dbapi_connection, _record):
    """Enable pgvector's iterative scan on every new connection.

    Why this matters for §4 (search must scale without rewriting the logic):
    every Memory query is filtered by user_id. A plain HNSW scan applies that
    filter *after* collecting its candidate list, so on a large multi-tenant
    table a tenant's own rows can fall outside the candidate window and the
    query silently returns fewer hits than requested. `relaxed_order` makes
    pgvector keep scanning until it has enough rows that satisfy the filter —
    a little latency for correct recall. Set at connect time so that no
    individual query site can forget it.
    """
    try:
        with dbapi_connection.cursor() as cur:
            cur.execute("SET hnsw.iterative_scan = relaxed_order")
        dbapi_connection.commit()
    except Exception:
        # pgvector < 0.8 lacks this GUC; plain HNSW still works correctly.
        dbapi_connection.rollback()

T = TypeVar("T")

# Models that belong to a tenant and therefore must always be filtered.
TENANT_MODELS = {Section, File, Chunk, Job}


def get_session() -> Iterable[Session]:
    """FastAPI dependency yielding a plain session (used for auth/global reads)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TenantScope:
    """All tenant data access goes through here.

    Usage:
        scope = TenantScope(db, user_id)
        sections = scope.all(Section)
        section = scope.get_or_none(Section, section_id)
    """

    def __init__(self, db: Session, user_id: str):
        if not user_id:
            raise ValueError("TenantScope requires a user_id")
        self.db = db
        self.user_id = user_id

    # -- internal ---------------------------------------------------------
    def _guard(self, model: Type[Any]) -> None:
        if model not in TENANT_MODELS:
            raise TypeError(
                f"{model.__name__} is not a tenant-scoped model; "
                "use the plain session for it."
            )

    def query(self, model: Type[T]) -> Select:
        """A SELECT already filtered to this tenant. Extend it freely."""
        self._guard(model)
        return select(model).where(model.user_id == self.user_id)

    # -- reads ------------------------------------------------------------
    def all(self, model: Type[T], *criteria, order_by=None) -> Sequence[T]:
        stmt = self.query(model)
        if criteria:
            stmt = stmt.where(*criteria)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        return self.db.execute(stmt).scalars().all()

    def get_or_none(self, model: Type[T], obj_id: str) -> Optional[T]:
        stmt = self.query(model).where(model.id == obj_id)
        return self.db.execute(stmt).scalars().first()

    def count(self, model: Type[T], *criteria) -> int:
        self._guard(model)
        stmt = select(func.count()).select_from(model).where(model.user_id == self.user_id)
        if criteria:
            stmt = stmt.where(*criteria)
        return int(self.db.execute(stmt).scalar() or 0)

    # -- writes -----------------------------------------------------------
    def add(self, obj: Any) -> Any:
        """Stamps user_id on the object so callers cannot create cross-tenant rows."""
        self._guard(type(obj))
        obj.user_id = self.user_id
        self.db.add(obj)
        return obj

    def delete(self, obj: Any) -> None:
        self._guard(type(obj))
        if obj.user_id != self.user_id:          # defence in depth
            raise PermissionError("cross-tenant delete blocked")
        self.db.delete(obj)

    def delete_where(self, model: Type[T], *criteria) -> int:
        self._guard(model)
        stmt = delete(model).where(model.user_id == self.user_id)
        if criteria:
            stmt = stmt.where(*criteria)
        return int(self.db.execute(stmt).rowcount or 0)

    def update_where(self, model: Type[T], values: dict, *criteria) -> int:
        self._guard(model)
        stmt = update(model).where(model.user_id == self.user_id)
        if criteria:
            stmt = stmt.where(*criteria)
        return int(self.db.execute(stmt.values(**values)).rowcount or 0)

    # -- misc -------------------------------------------------------------
    def user(self) -> Optional[User]:
        return self.db.get(User, self.user_id)

    def commit(self) -> None:
        self.db.commit()

    def flush(self) -> None:
        self.db.flush()


def init_db() -> None:
    """Create the pgvector extension, tables, and the HNSW index."""
    from sqlalchemy import text

    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()

    Base.metadata.create_all(engine)

    with engine.connect() as conn:
        # HNSW = approximate NN with good recall and fast build; the cosine
        # operator matches our L2-normalised embeddings.
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw "
            "ON chunks USING hnsw (embedding vector_cosine_ops)"
        ))
        conn.commit()
