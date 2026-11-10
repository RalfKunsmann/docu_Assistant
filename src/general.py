# general.py
from __future__ import annotations

from typing import Optional, Any, Tuple

from enum import Enum
import sqlparse
from PySide6.QtCore import QSettings

organisation: str = "Kunsmann-SEW"
application: str = "Docu-Assistant"
setting_block_default: str = "default"
setting_db_path: str = "db_path"
setting_root_dir: str = "root_dir"
setting_max_index_file_size_bytes: str = "max_index_file_size_bytes"
setting_max_searchresults: str = "max_searchresults"

DATABASE_FILENAME: str = "file_index.sqlite3"
DEFAULT_MAX_INDEX_FILE_SIZE_BYTES = 200 * 1024 * 1024  # 200 MB, ggf. anpassen

setting_block_mainWindow: str = "mainWindow"
setting_geometry: str = "geometry"
setting_windowState: str = "windowState"
setting_profile: str = "profile"
setting_search_in_text: str = "search_in_text"
setting_search_in_path: str = "search_in_path"

_settings: Optional[QSettings] = None

def _get_settings() -> QSettings:
    global _settings
    if _settings is None:
        _settings = QSettings(organisation, application)
    return _settings

class _SettingsProxy:
    def __getattr__(self, name: str):
        return getattr(_get_settings(), name)

settings = _SettingsProxy()

class FileExtension(str, Enum):
    TXT = "txt"
    MD = "md"
    PDF = "pdf"
    ODF_WRITER = "odt"
    ODF_CALC = "ods"
    DOCX = "docx"
    PPTX = "pptx"
    XLSX = "xlsx"
    EML = "eml"

SUPPORTED_EXTENSIONS: set[FileExtension] = {
    FileExtension.TXT,
    FileExtension.MD,
    FileExtension.PDF,
    FileExtension.ODF_WRITER,
    FileExtension.ODF_CALC,
    FileExtension.DOCX,
    FileExtension.XLSX,
    FileExtension.EML,
    # FileExtension.PPTX,
}

def get_sql_with_params(sql: str, params: ParamSeq) -> str: # type: ignore
    """
    Erzeugt aus einem parameterisierten SQL (mit ?-Platzhaltern)
    ein für Debug/Copy&Paste geeignetes SQL-Statement.

    Nur für Debugging/Logging gedacht, nicht zur Ausführung!
    """
    # SQL vorbereiten: % escapen, ? → %s
    fmt_sql: str = sql.replace('%', '%%').replace('?', '%s')

    # params in Tuple zwingen
    if isinstance(params, tuple):
        params_tuple: Tuple[Any, ...] = params # type: ignore
    else:
        params_tuple = tuple(params) # type: ignore

    def prep(p: Any) -> Any:
        if p is None:
            return 'NULL'
        if isinstance(p, (int, float)):
            return p
        # alles andere als String behandeln
        s = str(p).replace('%', '%%').replace("'", "''")
        return f"'{s}'"

    prepped: Tuple[Any, ...] = tuple(prep(p) for p in params_tuple)
    
    return fmt_sql % prepped

def print_sql_with_params(sql: str, params: ParamSeq) -> None: # type: ignore
    print(f'--- sql:\n{sqlparse.format(get_sql_with_params(str, params), reindent=True, keyword_case="upper")}') # type: ignore
