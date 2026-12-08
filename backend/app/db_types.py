"""Portable JSON column type.

MySQL uses the native JSON type; SQLite stores JSON as text. Both dialects are
supported so local development and the test suite never require a live server.
"""

from __future__ import annotations

from sqlalchemy import JSON
from sqlalchemy.dialects.mysql import JSON as MySQLJSON

JSONType = JSON().with_variant(MySQLJSON(), "mysql")
