# text_extraction.py

from __future__ import annotations

from typing import Iterable, NamedTuple, Callable, Optional, Any, cast

import logging 
import os
import re
import sqlite3
from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError
from docx import Document as DocxDocument
from pptx import Presentation
from openpyxl import load_workbook
from odf.opendocument import load as odf_load  # type: ignore[import]
from odf.text import P as OdfParagraph, Span as OdfSpan  # type: ignore[import]
from odf.table import Table as OdfTable, TableRow as OdfRow, TableCell as OdfCell  # type: ignore[import]
import email
import email.policy
from email.message import EmailMessage

from PySide6.QtCore import QCoreApplication

from general import SUPPORTED_EXTENSIONS, FileExtension, get_sql_with_params # type: ignore
from logging_config import initialize as initialize_logging

# ---------------------------------------------------------------------------
# Übersetzungs-Hilfsfunktion (kein QObject → QCoreApplication.translate)
# ---------------------------------------------------------------------------
def _tr(source_text: str) -> str:
    return QCoreApplication.translate("TextExtraction", source_text)

FTS5_OPS = {"AND", "OR", "NOT", "NEAR"}
NEAR_PREFIX_RE = re.compile(r'^\s*NEAR\s*:')
NEAR_INFIX_RE  = re.compile(r'\(\s*NEAR\s*:(.*?)\)')
# Tokenizer:
# - NEAR(...) als Ganzes
# - Klammern einzeln
# - AND/OR/NOT mit Wortgrenzen
# - der Rest: normale Wörter
TOKEN_RE = re.compile(
    r'NEAR\([^)]*\)'          # 1: kompletter NEAR-Block
    r'|\('                    # 2: öffnende Klammer
    r'|\)'                    # 3: schließende Klammer
    r'|\bAND\b'               # 4: AND
    r'|\bOR\b'                # 5: OR
    r'|\bNOT\b'               # 6: NOT
    r'|[^()\s]+'              # 7: sonstiges Token
    , re.IGNORECASE
)

# Mapping der erlaubten Operator-Synonyme auf kanonische FTS/Logik-Operatoren
_OP_SYNONYMS = {
    # logisch
    "UND": "AND",
    "ODER": "OR",
    "NICHT": "NOT",
    "WIE": "LIKE",
    "NAHE": "NEAR",
    "Y": "AND",
    "O": "OR",
    "NO": "NOT",
    "COMO": "LIKE",
    "CERCA ": "NEAR",
    "NEAR": "NEAR",
    "AND": "AND",
    "OR": "OR",
    "NOT": "NOT",
    "LIKE": "LIKE",
    # Symbole
    "&": "AND",
    "|": "OR",
    "!": "NOT",
    "<": "NEAR",   # falls du < als NAHE verwenden willst
    "~": "LIKE",
}

#_OP_TOKEN_RE = re.compile(r'\b(?:und|oder|nicht|nahe|near|and|or|not)\b|[&|!<]', re.IGNORECASE)
_OP_TOKEN_RE = re.compile(r'\b(?:und|oder|nicht|nahe|y|o|no|cerca|near|and|or|not)\b|[&|!<]', re.IGNORECASE)

class EmptyPdfError(ValueError):
    pass

class EmptyOrUnreadablePdfError(ValueError):
    pass

def is_supported_file(path: Path) -> bool:
    suffix = path.suffix.lower()
    return suffix in SUPPORTED_EXTENSIONS

def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")

def read_pdf_file(path: Path) -> str:
    # 0-Byte früh raus
    if path.stat().st_size == 0:
        raise EmptyOrUnreadablePdfError(f"PDF ist leer (0 Bytes): {path}")

    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        # Ungültige oder kaputte PDF
        raise EmptyOrUnreadablePdfError(f"PDF kann nicht gelesen werden: {path}") from exc

    try:
        num_pages: int = len(reader.pages)
    except FileNotDecryptedError as exc:
        # Passwort-geschützte / verschlüsselte PDFs überspringen
        raise EmptyOrUnreadablePdfError(f"PDF ist verschlüsselt: {path}") from exc
    
    if num_pages == 0:
        raise EmptyOrUnreadablePdfError(f"PDF hat keine Seiten: {path}")    
    
    texts: list[str] = []
    for i in range(num_pages):
        try:
            page = reader.pages[i]
            extracted = page.extract_text() or ""
        except Exception:
            extracted = ""
        texts.append(extracted)

    content = "\n".join(texts)
    if not content.strip():
        raise EmptyOrUnreadablePdfError(f"PDF ist leer (kein Text extrahierbar): {path}")

    return content

def read_docx_file(path: Path) -> str:
    doc = DocxDocument(str(path))
    parts: list[str] = []

    for para in doc.paragraphs:
        text: str = para.text.strip()
        if text:
            parts.append(text)

    # Tabellen
    for table in doc.tables:
        for row in table.rows:
            cells_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells_text:
                parts.append(" | ".join(cells_text))

    return "\n".join(parts)

def read_pptx_file(path: Path) -> str:
    pres = Presentation(str(path))
    parts: list[str] = []

    for slide in pres.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                text: str = str(shape.text).strip() # type: ignore
                if text:
                    parts.append(text)

    return "\n".join(parts)

def read_xlsx_file(path: Path) -> str:
    wb = load_workbook(filename=str(path), data_only=True, read_only=True)
    parts: list[str] = []

    for sheet in wb.worksheets:
        parts.append(f"# Blatt: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            values = [str(v) for v in row if v is not None and str(v).strip()]
            if values:
                parts.append(" | ".join(values))

    return "\n".join(parts)

def read_odf_file(path: Path) -> str:
    """
    Liest Text aus .odt (Writer) und .ods (Calc) mit odfpy.
    Nutzt getElementsByType statt childNodes-Rekursion.
    """
    doc = odf_load(str(path))
    parts: list[str] = []

    # 1. Alle Paragraphen (Writer-Text, Zellen-Text usw.)
    for para in doc.getElementsByType(OdfParagraph): # type: ignore[no-any-return]
        para_text_parts: list[str] = []
        spans = cast(Any, para.getElementsByType(OdfSpan)) # type: ignore[no-any-return]
        for span in spans: # type: ignore[no-any-return]
            node = getattr(span, "firstChild", None) # type: ignore[no-any-return]
            if node is not None and hasattr(node, "data"):
                text = str(node.data).strip()
                if text:
                    para_text_parts.append(text)        # Falls der Absatz Text direkt (ohne Span) enthält:
        if not para_text_parts:
            node = getattr(para, "firstChild", None) # type: ignore[no-any-return]
            if node is not None and hasattr(node, "data"):
                text = str(node.data).strip()
                if text:
                    para_text_parts.append(text)
        line = " ".join(para_text_parts).strip()
        if line:
            parts.append(line)

    # 2. Tabellen (vor allem für Calc, aber auch Tabellen in Writer)
    tables = cast(Any, doc.getElementsByType(OdfTable)) # type: ignore[no-any-return]
    for table in tables:
        rows = cast(Any, table.getElementsByType(OdfRow)) # type: ignore[no-any-return]
        for row in rows:
            cell_texts: list[str] = []
            cells = cast(Any, row.getElementsByType(OdfCell)) # type: ignore[no-any-return]
            for cell in cells:
                cell_parts: list[str] = []
                paras = cast(Any, cell.getElementsByType(OdfParagraph)) # type: ignore[no-any-return]
                for para in paras:
                    para_text_parts: list[str] = []

                    spans = cast(Any, para.getElementsByType(OdfSpan)) # type: ignore[no-any-return]
                    for span in spans:
                        node = getattr(span, "firstChild", None)
                        if node is not None and hasattr(node, "data"):
                            text = str(node.data).strip()
                            if text:
                                para_text_parts.append(text)

                    if not para_text_parts:
                        node = getattr(para, "firstChild", None)
                        if node is not None and hasattr(node, "data"):
                            text = str(node.data).strip()
                            if text:
                                para_text_parts.append(text)

                    line = " ".join(para_text_parts).strip()
                    if line:
                        cell_parts.append(line)

                if cell_parts:
                    cell_texts.append(" ".join(cell_parts))

            if cell_texts:
                parts.append(" | ".join(cell_texts))

    return "\n".join(parts)

def read_eml_file(file_path: Path) -> str:
    """
    Liest eine .eml-Datei und extrahiert Header, Body und Attachment-Infos.
    Gibt den gesamten extrahierten Text als String zurück.
    """
    try:
        with file_path.open("rb") as f:
            msg: EmailMessage = email.message_from_binary_file(
                f, policy=email.policy.default
            )
    except Exception as e:
        initialize_logging()
        logger = logging.getLogger(__name__)
        logger.warning("Fehler beim Lesen der EML-Datei %s: %s", file_path, e)
        return ""

    parts: list[str] = []

    # --- Header ---
    header_fields = ("Subject", "From", "To", "Cc", "Date")
    for field in header_fields:
        value = msg.get(field)
        if value:
            parts.append(f"{field}: {value}")

    # --- Body (plain text bevorzugt, HTML als Fallback) ---
    body_text = _extract_eml_body(msg)
    if body_text:
        parts.append(body_text)

    # --- Attachments (nur Dateinamen auflisten) ---
    attachment_names = _collect_attachment_names(msg)
    if attachment_names:
        parts.append("Attachments: " + ", ".join(attachment_names))

    return "\n\n".join(parts)

def extract_text_from_file(path: Path) -> str:
    suffix: str = path.suffix.lower().replace('.', '')
    if suffix in [FileExtension.TXT.value, FileExtension.MD.value]:
        return read_text_file(path)
    if suffix == FileExtension.PDF.value:
        try:
            return read_pdf_file(path)
        except Exception as ex:
            initialize_logging()
            logger = logging.getLogger(__name__)
            logger.warning("%s", ex)
            return ""
    if suffix in [FileExtension.ODF_WRITER.value, FileExtension.ODF_CALC.value]:
        return read_odf_file(path)
    if suffix == FileExtension.DOCX.value:
        return read_docx_file(path)
    if suffix == FileExtension.XLSX.value:
        return read_xlsx_file(path)
    if suffix == FileExtension.EML.value:
        return read_eml_file(path)
    # if suffix == FileExtension.PPTX.value:
    #     return read_pptx_file(path)
    raise ValueError(f"Unsupported file type: {path}")

def get_file_metadata(path: Path) -> tuple[float, int]:
    stat = path.stat()
    modified_at = stat.st_mtime  # Unix-Timestamp (float)
    size_bytes = stat.st_size
    return modified_at, size_bytes

class IndexResult(NamedTuple):
    indexed: bool
    reason: str

def update_insert_document(
    conn: sqlite3.Connection,
    path: Path,
    content: str,
) -> IndexResult:
    modified_at, size_bytes = get_file_metadata(path)
    file_name = path.name
    path_str = str(path)

    cur = conn.execute(
        "SELECT id, modified_at FROM documents WHERE path = ?",
        (path_str,),
    )
    row = cur.fetchone()

    if row is not None:
        doc_id, existing_mtime = row
        if float(existing_mtime) == float(modified_at):
            return IndexResult(indexed=False, reason="unchanged")

        conn.execute(
            """
            UPDATE documents
               SET modified_at = ?, size_bytes = ?, file_name = ?
             WHERE id = ?
            """,
            (modified_at, size_bytes, file_name, doc_id),
        )

        # FTS-Eintrag neu aufbauen
        conn.execute("DELETE FROM documents_fts WHERE rowid = ?", (doc_id,))
        conn.execute(
            "INSERT INTO documents_fts(rowid, content) VALUES (?, ?)",
            (doc_id, content),
        )
        conn.commit()
        return IndexResult(indexed=True, reason="updated")

    # Neues Dokument
    cur = conn.execute(
        """
        INSERT INTO documents(path, file_name, modified_at, size_bytes)
        VALUES (?, ?, ?, ?)
        """,
        (path_str, file_name, modified_at, size_bytes),
    )
    doc_id = cur.lastrowid
    conn.execute(
        "INSERT INTO documents_fts(rowid, content) VALUES (?, ?)",
        (doc_id, content),
    )
    conn.commit()
    return IndexResult(indexed=True, reason="inserted")

class SearchHit(NamedTuple):
    path: str
    file_name: str
    size_bytes: int
    modified_at: float
    score: float
    
def _tokenize_filename_query(q: str) -> list[str]:
    # Trenne Klammern, Operatoren und Begriffe
    # Unterstützte Operatoren: AND, OR, NOT (auch in Klein-/Mischschreibung)
    pattern = r"\s*([()])\s*|\s+(AND|OR|NOT)\s+|\s+"
    tokens: list[str] = []
    pos = 0
    while pos < len(q):
        m = re.search(pattern, q[pos:], flags=re.IGNORECASE)
        if not m:
            tokens.append(q[pos:].strip())
            break
        start, end = m.span()
        if int(start) > 0:
            tokens.append(q[pos:pos+start].strip())
        op = m.group(1) or m.group(2)
        if op:
            tokens.append(op.upper())
        pos += end
    return [t for t in tokens if t]

def _filename_tokens_to_sql(tokens: list[str], col: str = "d.path") -> tuple[str, list[str]]:
    """
    Sehr einfacher Shunting-Yard für AND/OR/NOT + Klammern.
    Erzeugt SQL-Fragment und Parameterliste.
    """
    prec = {"NOT": 3, "AND": 2, "OR": 1}
    output: list = [] # type: ignore
    ops: list[str] = []

    def push_op(op: str):
        while ops and ops[-1] != "(" and prec.get(ops[-1], 0) >= prec.get(op, 0):
            output.append(ops.pop()) # type: ignore
        ops.append(op)

    for tok in tokens:
        if tok == "(":
            ops.append(tok)
        elif tok == ")":
            while ops and ops[-1] != "(":
                output.append(ops.pop()) # type: ignore
            if not ops:
                raise ValueError(_tr("Unbalanced parentheses in filename query"))
            ops.pop()
        elif tok.upper() in ("AND", "OR", "NOT"):
            push_op(tok.upper())
        else:
            # Suchbegriff
            output.append(("TERM", tok)) # type: ignore

    while ops:
        op = ops.pop()
        if op == "(":
            raise ValueError(_tr("Unbalanced parentheses in filename query"))
        output.append(op) # type: ignore

    # RPN -> SQL
    stack: list[tuple[str, list[str]]] = []

    for item in output: # type: ignore
        if isinstance(item, tuple) and item[0] == "TERM":
            term = item[1] # type: ignore
            stack.append((f"{col} LIKE ?", [f"%{term}%"]))
        elif item == "NOT":
            expr, params = stack.pop()
            stack.append((f"NOT ({expr})", params))
        elif item in ("AND", "OR"):
            right_expr, right_params = stack.pop()
            left_expr, left_params = stack.pop()
            stack.append((f"({left_expr} {item} {right_expr})", left_params + right_params))
        else:
            raise RuntimeError(_tr("Internal parser error"))

    if len(stack) != 1:
        raise RuntimeError(_tr("Internal parser error (stack size != 1)"))

    return stack[0]

def _build_near(expr: str) -> str:
    # expr z.B. 'rechnung, gehalt, 50'
    parts = [p.strip() for p in expr.split(",") if p.strip()]
    if len(parts) < 2:
        # Fallback: einfache UND-Suche
        tokens = expr.split()
        return " ".join(f'"{t.replace("\"", "\"\"")}"' for t in tokens)

    term1, term2 = parts[0], parts[1]
    dist = parts[2] if len(parts) >= 3 else None

    t1 = '"' + term1.replace('"', '""') + '"'
    t2 = '"' + term2.replace('"', '""') + '"'

    if dist:
        d = dist.strip()
        return f'NEAR({t1} {t2}, {d})' if d.isdigit() else f'NEAR({t1} {t2})'
    return f'NEAR({t1} {t2})'

def _normalize_fts5_query(ui_query: str) -> str:
    ui_query = ui_query.strip()
    if not ui_query:
        return ""

    # 1) infix: (near: rechnung, gehalt, 50) → NEAR("..." "...", 50)
    def _infix_repl(m: re.Match) -> str: # type: ignore
        inner = m.group(1) # type: ignore
        return _build_near(inner) # type: ignore

    ui_query = NEAR_INFIX_RE.sub(_infix_repl, ui_query) # type: ignore

    # 2) Präfix: near: rechnung, gehalt, 50
    m = NEAR_PREFIX_RE.match(ui_query)
    if m:
        rest = ui_query[m.end():].strip()
        if not rest:
            return ""
        return _build_near(rest)

    # 3) Fallback: UND-Suche, mit Operatoren/Klammern/NEAR(...) unverändert
    tokens = TOKEN_RE.findall(ui_query)

    def norm_token(t: str) -> str:
        u = t.upper()
        if u in FTS5_OPS:
            return u
        if t in ("(", ")"):
            return t
        if u.startswith("NEAR("):
            return t
        return f"\"{t.replace('\"', '\"\"')}\""

    return " ".join(norm_token(t) for t in tokens)

def _normalize_operator_syntax(q: str) -> str:
    if not q:
        return q

    def _repl(m: re.Match) -> str: # type: ignore
        tok = m.group(0) # type: ignore
        # Symbole direkt nachschlagen
        if tok in ("&", "|", "!", "<"):
            return _OP_SYNONYMS[tok]
        # Wörter case-insensitive nachschlagen
        key = tok.upper() # type: ignore
        return _OP_SYNONYMS.get(key, tok) # type: ignore

    return _OP_TOKEN_RE.sub(_repl, q) # type: ignore

def _build_search_clause(
    content_query: str,
    filename_query: str,
    query_strict: bool,
) -> tuple[str, list[str]]:
    if not content_query and not filename_query:
        raise ValueError(_tr("content_query oder filename_query muss angegeben werden"))

    if content_query:
        content_query = _normalize_operator_syntax(content_query)
    if filename_query:
        filename_query = _normalize_operator_syntax(filename_query)

    clauses: list[str] = []
    params: list[str] = []

    if content_query:
        fts_query = _normalize_fts5_query(content_query)
        clauses.append("documents_fts.rowid IN (SELECT rowid FROM documents_fts\n"
                       f"{' ' * 45}WHERE documents_fts MATCH ?)")
        params.append(fts_query)

    if filename_query:
        tokens = _tokenize_filename_query(filename_query)
        if len(tokens) == 1 and tokens[0] not in ("AND", "OR", "NOT"):
            # einfacher Fall, kein Operator
            clauses.append("d.path LIKE ?")
            params.append(f"%{tokens[0]}%")
        else:
            fn_sql, fn_params = _filename_tokens_to_sql(tokens, col="d.path")
            clauses.append(fn_sql)
            params.extend(fn_params)
            
    if len(clauses) == 1:
        where_sql = "          WHERE " + clauses[0]
    else:
        op = " AND " if query_strict else " OR "
        where_sql = "          WHERE (" + op.join(clauses) + ")"

    return where_sql, params

def _extract_eml_body(msg: EmailMessage) -> str:
    """Extrahiert den Body – plain/text bevorzugt, HTML als Fallback."""
    body = msg.get_body(preferencelist=("plain",))
    if body is not None:
        content = body.get_content()
        if isinstance(content, str) and content.strip():
            return content.strip()

    # Fallback: HTML-Body, Tags strippen
    body = msg.get_body(preferencelist=("html",))
    if body is not None:
        content = body.get_content()
        if isinstance(content, str) and content.strip():
            return _strip_html(content).strip()

    return ""

def _strip_html(html: str) -> str:
    """Entfernt HTML-Tags und dekodiert gängige Entities."""
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&#\d+;", "", text)
    text = re.sub(r" {2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text

def _collect_attachment_names(msg: EmailMessage) -> list[str]:
    """Sammelt die Dateinamen aller Attachments."""
    names: list[str] = []
    for part in msg.iter_attachments():
        filename = part.get_filename()
        if filename:
            names.append(filename)
    return names

def search_documents(
    conn: sqlite3.Connection,
    content_query: str = "",
    filename_query: str = "",
    order_by: str = "",
    order_direction: str = "",
    query_strict: bool = False,
    limit: int = 20,
) -> tuple[list[SearchHit], int, int]:
    # Inneres Select: MATCH + bm25(), noch ohne Window-Funktion
    base_sql = """
        WITH ranked AS (
            SELECT d.path,
                   d.file_name,
                   d.size_bytes,
                   d.modified_at,
                   bm25(documents_fts) * -1 AS score
              FROM documents_fts
              JOIN documents AS d
                ON d.id = documents_fts.rowid
    """

    where_sql, params = _build_search_clause(content_query, filename_query, query_strict)

    # Äußeres Select: Window-Function count(*) OVER (), ORDER BY + LIMIT
    sql = base_sql + where_sql + f"""
        )
        SELECT path,
            file_name,
            size_bytes,
            modified_at,
            score,
            count(*) OVER () AS total_matches,
            (SELECT count(*) FROM documents) AS all_docs
        FROM ranked
        ORDER BY {order_by} {order_direction}
        LIMIT ?
    """
    params = list(params)
    params.append(str(limit))  # als int übergeben

    initialize_logging()
    logger = logging.getLogger(__name__)
    logger.info("content_query: '%s', filename_query: '%s', query_strict: %s", content_query, filename_query, query_strict)
    logger.info("query: %s", get_sql_with_params(sql, params))

    cur = conn.execute(sql, params)
    rows = cur.fetchall()

    hits: list[SearchHit] = []
    total_matches = 0
    total_docs = 0

    for path, file_name, size_bytes, modified_at, score, total, all_docs in rows:
        hits.append(
            SearchHit(
                path=path,
                file_name=file_name,
                size_bytes=size_bytes,
                modified_at=modified_at,
                score=float(score),
            )
        )
        total_matches = int(total)
        total_docs = int(all_docs)

    if not rows:
        total_matches = 0
        total_docs = conn.execute("SELECT count(*) FROM documents").fetchone()[0]

    return hits, total_matches, total_docs

def should_skip_path(path: Path, max_file_size: int) -> bool:
    name = path.name

    # Office-/LibreOffice-Lockdateien (~$Dateiname.docx)
    if name.startswith("~$"):
        return True

    # LibreOffice-spezifische Lockdateien: .~lock.Dateiname.ext#
    if name.startswith(".~lock.") and name.endswith("#"):
        return True

    # Allgemeine temporäre/Backup-Dateien (Heuristiken)
    #    - Dateien, die auf ~ enden (Datei.txt~)
    #    - .swp, .swx (Vim/LibreOffice-Backups)
    #    - .tmp, .bak
    TEMP_SUFFIXES = {".tmp", ".bak", ".swp", ".swx"}
    if name.endswith("~"):
        return True
    if path.suffix.lower() in TEMP_SUFFIXES:
        return True

    # 0-Byte-Dateien
    try:
        size = path.stat().st_size
    except OSError:
        # Wenn stat() scheitert (z.B. Permission), Datei überspringen
        return True

    # Sehr große Dateien (konfigurierbar)
    if int(size) > max_file_size:
        return True

    if size == 0:
        return True

    return False

def iter_supported_files(
    root: Path, 
    max_file_size: int,
    progress_cb: Optional[Callable[[tuple], None]] = None,) -> Iterable[Path]: # type: ignore
    initialize_logging()
    logger: logging.Logger = logging.getLogger(__name__)
    for pattern in SUPPORTED_EXTENSIONS:
        logger.info(f"Suche nach {pattern.value}-Dateien")
        if progress_cb:
            progress_cb(("log", _tr("Searching {0}-files").format(pattern.value)))
        for path in root.rglob(f'*.{pattern.value}'):
            if path.is_file() and not should_skip_path(path, max_file_size):
                yield path

def update_index(
    conn: sqlite3.Connection,
    root: Path,
    max_file_size: int,
    progress_cb: Optional[Callable[[tuple], None]] = None, # type: ignore
) -> None:
    initialize_logging()
    logger: logging.Logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)
    logger.info('Start der Indexierung')
    if progress_cb:
        progress_cb(("start", None))

    checked_files = -1
    processed_files = -1

    try:
        total_hint: int = sum(1 for _ in iter_supported_files(root, max_file_size, progress_cb=progress_cb))
    except Exception:
        total_hint = None # type: ignore
            
    for file_path in iter_supported_files(root, max_file_size, progress_cb=progress_cb):
        checked_files += 1

        modified_at, size_bytes = get_file_metadata(file_path)
                
        row = conn.execute(
            "SELECT id, modified_at, size_bytes FROM documents WHERE path = ?",
            (str(file_path),),
        ).fetchone()

        if row is not None:
            _, db_mtime, db_size = row
            if float(db_mtime) == float(modified_at) and int(db_size) == int(size_bytes):
                if progress_cb:
                    progress_cb(("progress", checked_files, processed_files + 1, total_hint))                # unverändert -> nächste Datei
                continue

        processed_files += 1
        logger.info("Datei indexiert: %05d %s", checked_files, file_path)
        if progress_cb:
            progress_cb(("log", _tr("Indexing: {0}").format(file_path)))

        content = extract_text_from_file(file_path)
        update_insert_document(conn, file_path, content)

        if progress_cb:
            progress_cb(("progress", checked_files, processed_files, total_hint))

    logger.info('Nicht mehr existierende Dateien ermitteln')
    if progress_cb:
        progress_cb(("log", _tr("Detect files that no longer exist")))
    cursor = conn.cursor()
    cursor.execute("SELECT id, path FROM documents")

    missing_ids: list[int] = []

    for doc_id, path in cursor:
        if not os.path.isfile(path):
            logger.info('--- für löschen vorgemerkt: %s', path)
            missing_ids.append(doc_id)

    deleted_count = 0

    if missing_ids:
        logger.info('Nicht mehr existierende Dateien aus Datenbank löschen')
        if progress_cb:
            progress_cb(("log", _tr("Remove non-existent files from database")))
        placeholders_ids = ",".join("?" for _ in missing_ids)
        sql_docs = f"DELETE FROM documents WHERE id IN ({placeholders_ids})"
        cursor.execute(sql_docs, missing_ids)
        conn.commit()
        deleted_count = len(missing_ids)

    if processed_files == -1: processed_files = 0
    if checked_files == -1: checked_files = 0
    
    logger.info(
        "Ende der Indexierung – __geprüft__: %d – __indexiert__: %d – __gelöscht__: %d",
        checked_files,
        processed_files,
        deleted_count,
    )

    if progress_cb:
        progress_cb(("finished", (checked_files, processed_files, deleted_count)))