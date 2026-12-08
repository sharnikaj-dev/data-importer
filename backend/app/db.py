"""Database engine setup, automatic schema creation, and seed data."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from flask import Flask, current_app
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from .models import Base, TargetSchema

logger = logging.getLogger(__name__)

SEED_SCHEMAS: list[dict] = [
    {
        "name": "Customer Contacts",
        "description": "Standard contact records for CRM and marketing onboarding.",
        "fields": [
            {"name": "full_name", "type": "string", "required": True},
            {"name": "email", "type": "email", "required": True},
            {
                "name": "phone",
                "type": "string",
                "required": False,
                "regex": r"^[0-9+() -]{7,20}$",
            },
            {"name": "company", "type": "string", "required": False},
            {
                "name": "plan_tier",
                "type": "string",
                "required": True,
                "allowed_values": ["free", "pro", "enterprise"],
            },
        ],
    },
    {
        "name": "Product Inventory",
        "description": "Catalog records used to sync inventory into a storefront.",
        "fields": [
            {
                "name": "sku",
                "type": "string",
                "required": True,
                "regex": r"^[A-Z0-9][A-Z0-9-]{2,19}$",
            },
            {"name": "name", "type": "string", "required": True},
            {"name": "price", "type": "number", "required": True},
            {"name": "stock_qty", "type": "integer", "required": True},
            {
                "name": "category",
                "type": "string",
                "required": True,
                "allowed_values": ["electronics", "apparel", "home", "outdoors", "other"],
            },
        ],
    },
]


def _mask_url(url: str) -> str:
    try:
        parsed = make_url(url)
        return parsed.render_as_string(hide_password=True)
    except Exception:
        return "<invalid database url>"


def _ensure_mysql_database(url: str) -> None:
    """Create the configured MySQL database if it does not exist yet."""
    parsed = make_url(url)
    database = parsed.database
    if not database:
        raise ValueError("DATABASE_URL must include a database name.")
    if not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise ValueError("Database name may only contain letters, numbers, and underscores.")

    server_engine = create_engine(parsed.set(database="mysql"), pool_pre_ping=True)
    try:
        with server_engine.begin() as connection:
            connection.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{database}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
    finally:
        server_engine.dispose()


def _build_engine(url: str) -> Engine:
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_recycle"] = 3600
    return create_engine(url, **kwargs)


def _seed_schemas(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        for seed in SEED_SCHEMAS:
            exists = session.scalar(
                select(TargetSchema).where(TargetSchema.name == seed["name"])
            )
            if exists is None:
                session.add(
                    TargetSchema(
                        name=seed["name"],
                        description=seed["description"],
                        fields_json=seed["fields"],
                    )
                )
        session.commit()


def init_db(app: Flask) -> None:
    """Create tables, seed built-in schemas, and attach the session factory."""
    configured_url: str = app.config["DATABASE_URL"]
    active_url = configured_url
    fallback_active = False

    if configured_url.startswith("mysql"):
        try:
            _ensure_mysql_database(configured_url)
            engine = _build_engine(configured_url)
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover - depends on local MySQL
            if not app.config.get("ALLOW_SQLITE_FALLBACK", True):
                raise
            logger.warning(
                "MySQL is unavailable (%s). Falling back to SQLite for local development.",
                exc,
            )
            sqlite_path = Path(app.config["SQLITE_FALLBACK_PATH"]).resolve()
            sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            active_url = f"sqlite:///{sqlite_path.as_posix()}"
            engine = _build_engine(active_url)
            fallback_active = True
    else:
        engine = _build_engine(configured_url)
        if configured_url.startswith("sqlite:///"):
            db_path = configured_url.replace("sqlite:///", "", 1)
            if db_path and db_path != ":memory:":
                Path(db_path).resolve().parent.mkdir(parents=True, exist_ok=True)

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    _seed_schemas(session_factory)

    app.extensions["db_engine"] = engine
    app.extensions["session_factory"] = session_factory
    app.config["ACTIVE_DATABASE_URL"] = _mask_url(active_url)
    app.config["DATABASE_IS_FALLBACK"] = fallback_active

    logger.info("Database ready at %s", app.config["ACTIVE_DATABASE_URL"])


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional session scoped to one request/service operation."""
    session_factory: sessionmaker[Session] | None = current_app.extensions.get(
        "session_factory"
    )
    if session_factory is None:
        raise RuntimeError("Database is not initialized.")

    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
