from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base for all CareFlow models."""


def _build_engine(database_url: str):
    # Many managed PostgreSQL providers issue the standard scheme; choose the installed psycopg 3 driver.
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)


def set_tenant_rls_context(
    db: Session,
    organization_id: Optional[str],
    is_super_admin: bool = False,
) -> None:
    """
    Set PostgreSQL transaction-local variables for Row-Level Security (RLS).
    On SQLite (used for lightweight local tests), tenant isolation is enforced
    explicitly in repository queries and FastAPI dependencies.
    """
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql" and settings.ENABLE_PG_RLS:
        org_val = str(organization_id) if organization_id else ""
        super_val = "true" if is_super_admin else "false"
        db.execute(
            text("SELECT set_config('app.current_organization_id', :org_id, true)"),
            {"org_id": org_val},
        )
        db.execute(
            text("SELECT set_config('app.is_super_admin', :is_super, true)"),
            {"is_super": super_val},
        )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
