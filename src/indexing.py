# main.py

from __future__ import annotations

from pathlib import Path
from sqlite3 import Connection

from database_access import create_connection, init_schema
from text_extraction import update_index # type: ignore
from general import settings, setting_block_default, setting_db_path, setting_root_dir, setting_max_index_file_size_bytes, DEFAULT_MAX_INDEX_FILE_SIZE_BYTES

def main() -> None:

    db_path: Path = Path(settings.value(f"{setting_block_default}/{setting_db_path}", ""))
    conn: Connection = create_connection(db_path)

    init_schema(conn)

    root_dir: Path = Path(settings.value(f"{setting_block_default}/{setting_root_dir}", ""))
    max_file_size: int = settings.value(f"{setting_block_default}/{setting_max_index_file_size_bytes}", DEFAULT_MAX_INDEX_FILE_SIZE_BYTES)
    update_index(conn, root_dir, max_file_size, None)

    return

if __name__ == "__main__":
    main()