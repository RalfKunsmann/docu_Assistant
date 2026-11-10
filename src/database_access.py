# database_access.py

from __future__ import annotations

import sqlite3
from pathlib import Path


def create_connection(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn

def init_schema(conn: sqlite3.Connection, force_new: bool = False) -> None:
    
    if force_new:
        version: int = 0
    else:
        version: int = get_db_version(conn)
    if version == 0:
            conn.executescript(
                """
                DROP TRIGGER IF EXISTS documents_ad;
                DROP TABLE IF EXISTS documents_fts;
                DROP TABLE IF EXISTS documents;
                CREATE TABLE documents (
                    id          INTEGER PRIMARY KEY,
                    path        TEXT NOT NULL UNIQUE,
                    file_name   TEXT NOT NULL,
                    modified_at REAL NOT NULL,
                    size_bytes  INTEGER NOT NULL
                );
                CREATE VIRTUAL TABLE documents_fts
                USING fts5(
                    content,
                    tokenize = "unicode61 tokenchars 'äöüÄÖÜßáéíóúàèìòùâêîôûçñÁÉÍÓÚÀÈÌÒÙÂÊÎÔÛÇÑ'"
                );
                CREATE TRIGGER documents_ad
                AFTER DELETE ON documents
                BEGIN
                    DELETE FROM documents_fts WHERE rowid = old.id;
                END;
                """
            )
            set_db_version(conn, 1)
    if version == 1:
        return
    if version == -1:
        raise RuntimeError(f"Unsupported DB schema version: {version}")
            
    conn.commit()
    
def get_db_version(conn: sqlite3.Connection) -> int:
    cur = conn.execute("PRAGMA user_version;")
    return cur.fetchone()[0]

def set_db_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute(f"PRAGMA user_version = {version};")    