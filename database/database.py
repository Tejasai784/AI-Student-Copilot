from contextlib import contextmanager
import importlib.util
from typing import Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.pool import NullPool, StaticPool
from backend.config import settings
from backend.logging_config import logger


def normalize_database_url(raw_url: str) -> str:
    """Normalizes PostgreSQL connection strings (e.g. Render/Neon/Supabase postgres://) to SQLAlchemy + psycopg."""
    url = (raw_url or "").strip().strip("'\"")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        if importlib.util.find_spec("psycopg") is not None:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        elif importlib.util.find_spec("psycopg2") is not None:
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def build_engine_kwargs(database_url: str) -> dict:
    """Builds SQLAlchemy create_engine kwargs tuned for SQLite or managed/pooled PostgreSQL."""
    is_sqlite = database_url.startswith("sqlite")
    is_memory_sqlite = is_sqlite and ":memory:" in database_url
    kwargs = {"echo": False, "pool_pre_ping": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        kwargs["poolclass"] = StaticPool if is_memory_sqlite else NullPool
    else:
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10
        kwargs["pool_recycle"] = 300
        # Disable psycopg3 client-side auto-prepared statements for PgBouncer transaction poolers (Neon/Supabase)
        if database_url.startswith("postgresql+psycopg://"):
            kwargs["connect_args"] = {"prepare_threshold": None}
    return kwargs


def sync_users_sequence(db: Session) -> None:
    """Advances PostgreSQL users.id serial/identity sequence past MAX(id) after explicit id=1 seeding."""
    bind = db.get_bind() if hasattr(db, "get_bind") else getattr(db, "bind", None)
    dialect = getattr(bind, "dialect", None)
    if getattr(dialect, "name", "") != "postgresql":
        return
    try:
        db.execute(
            text(
                "SELECT setval("
                "pg_get_serial_sequence('users', 'id'), "
                "COALESCE((SELECT MAX(id) FROM users), 1), "
                "true"
                ") WHERE pg_get_serial_sequence('users', 'id') IS NOT NULL"
            )
        )
    except Exception as exc:
        logger.warning(f"PostgreSQL users sequence sync skipped: {exc}")


RESOLVED_DATABASE_URL = normalize_database_url(settings.DATABASE_URL)
IS_SQLITE = RESOLVED_DATABASE_URL.startswith("sqlite")
IS_MEMORY_SQLITE = IS_SQLITE and ":memory:" in RESOLVED_DATABASE_URL


def get_database_engine_label() -> str:
    """Returns human-readable active database engine label."""
    if IS_SQLITE:
        return "SQLite 3 (WAL mode)"
    if "postgres" in RESOLVED_DATABASE_URL.lower():
        return "PostgreSQL (Pooled)"
    return "SQL Relational Engine"


# Engine configuration tuned per dialect for concurrency & reliability
engine_kwargs = build_engine_kwargs(RESOLVED_DATABASE_URL)
engine = create_engine(RESOLVED_DATABASE_URL, **engine_kwargs)

# Configure SQLite PRAGMAs (WAL + busy_timeout + foreign keys) on every connection
if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        if not IS_MEMORY_SQLITE:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session scope."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_additive_columns() -> None:
    """Safely adds additive columns to pre-existing tables without dropping data."""
    try:
        insp = inspect(engine)
        if "document_chunks" in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns("document_chunks")}
            if "embedding_json" not in cols:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE document_chunks ADD COLUMN embedding_json TEXT"))
                logger.info("Added additive column document_chunks.embedding_json.")
    except Exception as e:
        logger.warning(f"Additive schema check skipped: {e}")


def init_db() -> None:
    """Initializes the database tables and ensures default user exists."""
    try:
        import database.models  # Ensure models are imported before creating tables
        Base.metadata.create_all(bind=engine)
        _ensure_additive_columns()
        logger.info(f"Database tables initialized successfully ({get_database_engine_label()}).")
        if IS_SQLITE and settings.APP_ENV.lower() == "production":
            logger.warning(
                "Running SQLite in production! On ephemeral hosting (e.g. Render free tier), "
                "registered users and data will be wiped on restart or redeploy. "
                "Set DATABASE_URL to a persistent PostgreSQL database."
            )

        # Ensure default student user exists to satisfy foreign key constraints
        from database.crud import ensure_default_user
        with get_db() as db:
            ensure_default_user(db)
            sync_users_sequence(db)
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}", exc_info=True)
        raise

