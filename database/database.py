"""
SQLite helpers for ExposureEcho.

The connection is stored on Flask's request-scoped ``g`` object and closed
automatically when the request finishes. All queries in the app use
parameterised SQL (``?`` placeholders) to avoid SQL injection.
"""

import os
import sqlite3
from pathlib import Path

import click
from flask import current_app, g


def get_db():
    """Return a shared SQLite connection for the current app context."""
    if "db" not in g:
        db_path = current_app.config["DATABASE"]
        parent = Path(db_path).parent
        if str(parent) and str(parent) != ".":
            parent.mkdir(parents=True, exist_ok=True)

        g.db = sqlite3.connect(db_path)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    """Close the database connection at the end of an app context."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create all tables and indexes from schema.sql (safe to run repeatedly)."""
    db = get_db()
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as schema_file:
        db.executescript(schema_file.read())
    db.commit()


@click.command("init-db")
def init_db_command():
    """CLI command: create the database schema."""
    init_db()
    click.echo(f"Database ready at: {current_app.config['DATABASE']}")


def init_app(app):
    """Register database lifecycle hooks and the init-db command."""
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
