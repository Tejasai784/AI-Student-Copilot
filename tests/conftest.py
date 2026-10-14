import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from database.database import Base
from database.models import StudentProfile, Subject, SyllabusTopic
from database.crud import ensure_default_user

from rag.vector_store import get_vector_store

@pytest.fixture(autouse=True)
def clean_vector_store_for_tests():
    """Ensures vector store is isolated during test runs."""
    v_store = get_vector_store()
    original_meta = list(v_store.metadata)
    original_vectors = v_store.vectors.copy() if v_store.vectors is not None else None
    v_store.clear()
    yield
    # Restore original index after test
    v_store.metadata = original_meta
    v_store.vectors = original_vectors
    v_store.save()


@pytest.fixture(scope="function")
def db_session():
    """Creates a fresh in-memory SQLite database for each test with foreign keys enforced."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
    db = TestingSessionLocal()
    
    try:
        ensure_default_user(db)
        db.commit()
        yield db
        db.commit()
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

