from contextlib import contextmanager
import importlib.util
from typing import Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.pool import NullPool, StaticPool
from backend.config import settings
from backend.logging_config import logger


def normalize_database_url(raw_url: str) -> str:
    """Normalizes PostgreSQL connection strings (e.g. Render/Heroku postgres://) to SQLAlchemy + psycopg."""
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        if importlib.util.find_spec("psycopg") is not None:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        elif importlib.util.find_spec("psycopg2") is not None:
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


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
engine_kwargs = {"echo": False, "pool_pre_ping": True}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    engine_kwargs["poolclass"] = StaticPool if IS_MEMORY_SQLITE else NullPool
else:
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    engine_kwargs["pool_recycle"] = 1800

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
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}", exc_info=True)
        raise

