"""Drop and recreate the end-to-end test database named in DATABASE_URL.

Refuses any database whose name does not end in ``_e2e``, so it can never wipe the dev data.
"""

import os
import sys

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"])
name = url.database or ""
if not name.endswith("_e2e"):
    sys.exit(f"Refusing to reset '{name}': the name must end in _e2e")

admin = url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
with psycopg.connect(admin, autocommit=True) as conn:
    target = sql.Identifier(name)
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(target))
    conn.execute(sql.SQL("CREATE DATABASE {}").format(target))
print(f"{name} is ready")
