from sqlalchemy import create_engine, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from backend.app.core.config import settings

# Configure SQLite or PostgreSQL
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1),
    connect_args=connect_args,
    pool_pre_ping=True,
    echo=False
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA cache_size=-8000")  # 8MB max cache for memory-limited environments
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

from fastapi import Request, HTTPException
from sqlalchemy.schema import CreateSchema


def workspace_engine(workspace):
    if workspace == "owner":
        return engine
    if workspace not in settings.WORKSPACE_ACCOUNTS or engine.dialect.name != "postgresql":
        raise ValueError("Unknown workspace")
    return engine.execution_options(schema_translate_map={None: "ws_" + workspace})


def provision():
    # create_all does not add indexes to a table that already exists.
    from backend.app.models.record import CollectedRecord
    def update_indexes(target):
        for index in CollectedRecord.__table__.indexes:
            if index.name in {"ix_records_recent", "ix_records_category_recent"}:
                index.create(bind=target, checkfirst=True)

    update_indexes(engine)
    for name in settings.WORKSPACE_ACCOUNTS:
        target = workspace_engine(name)
        with engine.begin() as connection:
            connection.execute(CreateSchema("ws_" + name, if_not_exists=True))
        Base.metadata.create_all(target)
        update_indexes(target)


def session_for(workspace):
    return SessionLocal(bind=workspace_engine(workspace), info={"workspace": workspace})


def get_db(request: Request):
    workspace = getattr(request.state, "workspace", None)
    if not workspace and settings.APP_ENV == "production":
        raise HTTPException(401, "Sign in required")
    db = session_for(workspace or "owner")
    try:
        yield db
    finally:
        db.close()

