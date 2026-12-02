import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config  # Loads backend/.env before reading DATABASE_URL.


class Base(DeclarativeBase):
    pass


LOCAL_DATABASE_URL = "postgresql+psycopg://inbox:inbox-local-dev@127.0.0.1:5433/inbox"


def postgres_url(value):
    # Hosted providers often return postgres:// or postgresql:// URLs.
    url = make_url(value)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must be a PostgreSQL URL (postgresql+psycopg://...).")
    return url


def make_engine(value):
    return create_engine(postgres_url(value), pool_pre_ping=True, pool_size=5,
                         max_overflow=2, connect_args={"connect_timeout": 10, "prepare_threshold": None},
                         hide_parameters=True)


engine = make_engine(os.getenv("DATABASE_URL") or LOCAL_DATABASE_URL)


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session

