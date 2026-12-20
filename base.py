from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


APP_NAME = "GestionLocation"
SCHEMA_PATH = Path(__file__).with_name("schema_location.sql")


def get_data_directory() -> Path:
    if os.name == "nt":
        root = os.environ.get("APPDATA")
        return Path(root) / APP_NAME if root else Path.home() / "AppData" / "Roaming" / APP_NAME

    root = os.environ.get("XDG_DATA_HOME")
    return (Path(root) if root else Path.home() / ".local" / "share") / APP_NAME


def get_database_path() -> Path:
    return get_data_directory() / "gestion_location.sqlite3"


def open_database(database_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(database_path) if database_path is not None else get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def backup_database(database_path: str | Path) -> Path | None:
    source_path = Path(database_path)
    if not source_path.is_file() or source_path.stat().st_size == 0:
        return None

    backup_directory = source_path.parent / "backups"
    backup_directory.mkdir(parents=True, exist_ok=True)
    date_stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    backup_path = backup_directory / f"{source_path.stem}-{date_stamp}{source_path.suffix}"
    if backup_path.exists():
        return backup_path

    source = sqlite3.connect(source_path)
    backup = sqlite3.connect(backup_path)
    try:
        source.backup(backup)
    finally:
        source.close()
        backup.close()
    return backup_path


def initialize_database(database_path: str | Path | None = None) -> Path:
    path = Path(database_path) if database_path is not None else get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        backup_database(path)

    connection = open_database(path)
    try:
        connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    finally:
        connection.close()
    return path
