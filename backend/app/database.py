import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Driven by the DATABASE_URL env var so switching backends needs no code change.
# SQLite is the local-dev default; for Postgres, set e.g.
#   export DATABASE_URL="postgresql+psycopg://user:password@localhost/examai"
DEFAULT_DATABASE_URL = "sqlite:///./examai.db"
SQLALCHEMY_DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)

# Render and several other providers expose a generic ``postgresql://`` URL.
# SQLAlchemy otherwise interprets that as the legacy psycopg2 driver, while
# this project deliberately installs Psycopg 3. Select the installed driver
# explicitly without requiring users to rewrite provider-issued credentials.
if SQLALCHEMY_DATABASE_URL.startswith("postgresql://"):
    SQLALCHEMY_DATABASE_URL = SQLALCHEMY_DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )

# check_same_thread is a SQLite-only argument; passing it to Postgres would error.
connect_args = (
    {"check_same_thread": False}
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
