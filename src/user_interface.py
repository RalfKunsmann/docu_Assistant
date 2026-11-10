# user_interface.py

#!/usr/bin/env python3

### Part 1

#region Imports
from __future__ import annotations

import os
import sys
import traceback
import locale
import logging
import threading
import queue
from typing import Final, Optional, cast, Tuple, Any, Callable
from pathlib import Path
from sqlite3 import Connection
from PySide6.QtCore import (
    Qt, QEvent, QByteArray, QUrl, QAbstractItemModel, QModelIndex,
    QSortFilterProxyModel, QTimer,
    QTranslator, QLocale, QLibraryInfo,                          # ← NEU
)
from PySide6.QtGui import QAction, QKeySequence, QStandardItemModel, QStandardItem, QDesktopServices, QTextCursor, QIcon, QActionGroup
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPlainTextEdit, QComboBox, QTableView, 
    QSplitter, QStackedWidget, QMenuBar, QToolBar, QStatusBar, QProgressBar,
    QMessageBox, QInputDialog, QSizePolicy, QHeaderView, QAbstractItemView
)

from general import (
    application, 
    setting_block_default, setting_db_path, setting_root_dir, setting_max_searchresults, setting_max_index_file_size_bytes,
    setting_block_mainWindow, setting_windowState, setting_geometry, setting_profile, setting_search_in_text, setting_search_in_path,
    settings, DEFAULT_MAX_INDEX_FILE_SIZE_BYTES
)
from database_access import create_connection, init_schema
from text_extraction import search_documents, update_index # type: ignore
import formating
from settings_dialog import SettingsDialog
from search_profile import SearchProfile, ensure_profiles_exist, save_profiles

import ctypes
from typing import Optional

from logging_config import initialize as initialize_logging

SUPPORTED = {"de", "es", "en"}

#endregion

# Rolle einmal typisiert definieren (funktioniert für PyQt5 und 6)
DISPLAY_ROLE: Final[int] = int(Qt.ItemDataRole.DisplayRole)

#region ExtPlainTextEdit
class ExtPlainTextEdit(QPlainTextEdit):
    def focusInEvent(self, e): # type: ignore
        super().focusInEvent(e)
        self.selectAll()

    def focusOutEvent(self, e): # type: ignore
        cursor = self.textCursor()
        cursor.clearSelection()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)
        super().focusOutEvent(e)

    def keyPressEvent(self, e): # type: ignore
        if e.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab): # type: ignore
            e.ignore()   # type: ignore
            return
        super().keyPressEvent(e)
#endregion

#region Temporär
def show_not_implemented(parent: QWidget, func_name: str) -> None:
    QMessageBox.information(
        parent,
        "Noch nicht implementiert",
        f"Funktion {func_name} noch nicht implementiert"
    )
#endregion

class MainWindow(QMainWindow):
#region Init UI
    def __init__(self):
        super().__init__()
        self.init_ok = False

        self.app = QApplication.instance()

        self.setWindowTitle(application)
        self.resize(1200, 800)
        
        self.sort_column_map: dict[str, int] = {
            "path": 0,
            "file_name": 1,
            "size_bytes": 2,
            "modified_at": 3,
            "score": 4,
        }

        self._create_actions()
        self._create_menus_and_toolbar()
        self._create_central_ui()
        self._create_statusbar()
        self._set_tab_order()

        self._profiles: list[SearchProfile] = ensure_profiles_exist()
        self._init_profile_combobox()

        self._restore_window_state()

        self._index_thread: threading.Thread | None = None
        self._index_queue: queue.Queue[Tuple[Any, ...]] = queue.Queue()
        self._index_poll_timer = QTimer(self)
        self._index_poll_timer.timeout.connect(self._poll_index_queue) # type: ignore[arg-type]
        self._index_poll_timer.start(200)  # alle 200 ms Queue pollen
        self._msg_box = QMessageBox(self)
        self._msg_box.setWindowTitle(application)
        
        if not self._ensure_database_available():
            self._msg_box.setIcon(QMessageBox.Icon.Critical)
            self._msg_box.setText(self.tr(
                "Wenn Sie kein Datenbankverzeichnis festlegen und nicht angeben, "
                "welches Verzeichnis indexiert werden soll, "
                "kann die Anwendung nicht gestartet werden.\n\n"
                "Bitte starten Sie die Anwendung ggf. erneut und legen Sie "
                "die notwendigen Einstellungen fest."))
            self._msg_box.exec()
            return  # init_ok bleibt False

        self.init_ok = True
#endregion 

# region Helpers
    def _current_sort_keys(self) -> tuple[str, str]:
        """Gibt (DB-Spaltenname, ASC/DESC) der aktuell gewählten Sortierung zurück."""
        checked = self.sort_action_group.checkedAction()
        if checked is not None:
            col_key, ord_key = checked.data()
            return col_key, "ASC" if ord_key == "asc" else "DESC"
        return "score", "DESC"
# end region

#region Aktionen 
    def _display_error_no_file_selected(self, text: str) -> None:
        self._msg_box.setIcon(QMessageBox.Icon.Critical)
        self._msg_box.setText(text)
        self._msg_box.setInformativeText(
            self.tr("Keine Suchergebnisse vorhanden oder keine Datei in Suchergebnissen gewählt."))
        self._msg_box.exec()
                
    def _restore_results_header_state(self) -> None:
        """Spaltenbreiten/Anordnung aus QSettings laden."""
        header_state: QByteArray | None = settings.value(
            "results/headerState",
            None,
            type=QByteArray,
        )
        if header_state is None or header_state.isEmpty():
            return

        header = self.tbl_results.horizontalHeader()
        if header is None:
            return

        header.restoreState(header_state)

    def _save_results_header_state(self) -> None:
        """Spaltenbreiten/Anordnung in QSettings speichern."""
        header = self.tbl_results.horizontalHeader()
        if header is None:
            return

        state: QByteArray = header.saveState()
        settings.setValue("results/headerState", state)
        settings.sync()

    def _setup_results_model(self) -> None:
        headers: list[str] = [
            self.tr("Pfad"),
            self.tr("Dateiname"),
            self.tr("Größe"),
            self.tr("Geändert am"),
            self.tr("Relevanz"),
        ]
        self._results_model.setColumnCount(len(headers))
        self._results_model.setHorizontalHeaderLabels(headers) # type: ignore[override]

    def _clear_results(self) -> None:
        self._results_model.removeRows(0, self._results_model.rowCount())

    def _build_search_page(self) -> QWidget:
        page = QWidget()
        layout = QGridLayout(page)
        layout.setVerticalSpacing(8)

        # --- Dateiinhalt ---
        lbl_where_content = QLabel(self.tr("Suchkriterien auf D&ateiinhalt:"))
        lbl_where_content.setStyleSheet("font-weight: bold;")
        self.ed_where_content = ExtPlainTextEdit()
        self.ed_where_content.setPlaceholderText(
            self.tr("Beispiele:\n"
            "  Klaus ODER Katrin\n"
            "  Strom Rechnung\n"
            "  nahe: rechnung, 2025, 10")
        )
        self.ed_where_content.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        h = self.ed_where_content.sizeHint().height()
        self.ed_where_content.setFixedHeight(int(h * 0.45))  # z.B. 60% der Standardhöhe
        lbl_where_content.setBuddy(self.ed_where_content)

        # --- Verzeichnis/Dateiname ---
        lbl_where_name = QLabel(self.tr("Suchkriterien auf &Verzeichnis/Dateiname:"))
        lbl_where_name.setStyleSheet("font-weight: bold;")
        self.ed_where_filepath = ExtPlainTextEdit()
        self.ed_where_filepath.setPlaceholderText(
            self.tr("Beispiele:\n"
            "  Rechnungen UND NICHT WIE Allgemein\n"
            "  Verträge ODER Versicherungen")
        )
        self.ed_where_filepath.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        h = self.ed_where_filepath.sizeHint().height()
        self.ed_where_filepath.setFixedHeight(int(h * 0.3))  # z.B. 60% der Standardhöhe
        lbl_where_name.setBuddy(self.ed_where_filepath)

        self.ed_where_filepath.setStyleSheet("QPlainTextEdit { border: 1px solid gray; }")
        self.ed_where_content.setStyleSheet("QPlainTextEdit { border: 1px solid gray; }")

        # --- Logik ---
        lbl_logic = QLabel(self.tr("&Kombination der Suchkriterien:"))
        lbl_logic.setStyleSheet("font-weight: bold;")
        self.cb_logic = QComboBox()
        self.cb_logic.addItems([ # type: ignore
            self.tr("(Dateiinhalt) UND (Verzeichnis/Dateiname)"),
            self.tr("(Dateiinhalt) ODER (Verzeichnis/Dateiname)"),
        ])
        lbl_logic.setBuddy(self.cb_logic)

        self.ed_where_filepath.setStyleSheet("QPlainTextEdit { border: 1px solid gray; }")
        self.ed_where_content.setStyleSheet("QPlainTextEdit { border: 1px solid gray; }")
        self.ed_where_content.setStyleSheet("QPlainTextEdit { border: 1px solid gray; }")

        # --- Layout ---
        layout.addWidget(lbl_where_content,   0, 0)
        layout.addWidget(self.ed_where_content, 1, 0, 1, 2)

        layout.addWidget(lbl_where_name,     2, 0)
        layout.addWidget(self.ed_where_filepath, 3, 0, 1, 2)

        layout.addWidget(lbl_logic,          4, 0)
        layout.addWidget(self.cb_logic,      4, 1)

        layout.setColumnStretch(1, 1)

        return page

    def _get_selected_row(self) -> Optional[int]:
        sel_model = self.tbl_results.selectionModel()
        if sel_model is None:
            return None

        index: QModelIndex = sel_model.currentIndex()
        if not index.isValid():
            selected = sel_model.selectedIndexes()
            if not selected:
                return None
            index = selected[0]

        view_model_opt: Optional[QAbstractItemModel] = self.tbl_results.model()
        if view_model_opt is None:
            return None

        view_model: QAbstractItemModel = view_model_opt

        # Proxy -> Source
        if isinstance(view_model, QSortFilterProxyModel):
            proxy_index: QModelIndex = index
            source_index: QModelIndex = view_model.mapToSource(proxy_index)
            source_model_opt = view_model.sourceModel()
            if source_model_opt is None:
                return None
            row: int = source_index.row()
        else:
            row = index.row()

        if row < 0:
            return None
        else:
            return row

    def _get_selected_file_path(self) -> Optional[Path]:
        sel_model = self.tbl_results.selectionModel()
        if sel_model is None:
            return None

        index: QModelIndex = sel_model.currentIndex()
        if not index.isValid():
            selected = sel_model.selectedIndexes()
            if not selected:
                return None
            index = selected[0]

        view_model_opt: Optional[QAbstractItemModel] = self.tbl_results.model()
        if view_model_opt is None:
            return None

        view_model: QAbstractItemModel = view_model_opt

        # Proxy -> Source
        if isinstance(view_model, QSortFilterProxyModel):
            proxy_index: QModelIndex = index
            source_index: QModelIndex = view_model.mapToSource(proxy_index)
            source_model_opt = view_model.sourceModel()
            if source_model_opt is None:
                return None
            src_model: QAbstractItemModel = source_model_opt
            row: int = source_index.row()
        else:
            src_model = view_model
            row = index.row()

        if row < 0:
            return None

        path_idx: QModelIndex = src_model.index(row, 0)
        name_idx: QModelIndex = src_model.index(row, 1)

        if not name_idx.isValid() or not path_idx.isValid():
            return None

        file_name = src_model.data(name_idx, DISPLAY_ROLE)
        dir_path = src_model.data(path_idx, DISPLAY_ROLE)

        if not isinstance(file_name, str) or not isinstance(dir_path, str):
            return None

        return Path(dir_path) / file_name

    def _collect_profile_from_ui(self, profile_name: str | None = None) -> SearchProfile:
        fts: str = self.ed_where_content.toPlainText() # type: ignore
        path_where: str = self.ed_where_filepath.toPlainText() # type: ignore
        logic: str = "AND" if "UND" in self.cb_logic.currentText().upper() else "OR"

        if profile_name is None:
            # für "Save" → Namen aus aktuellem Profil holen
            idx = self.cb_profile.currentIndex()
            data = self.cb_profile.itemData(idx)
            if data is not None:
                profile_name = data.name
            else:
                profile_name = self.tr("Neues Profil")

        return SearchProfile(
            profile_name=profile_name, # type: ignore
            fts_match=fts, # type: ignore
            path_where=path_where, # type: ignore
            logic=logic,
        )

    def _init_profile_combobox(self) -> None:
        self.cb_profile.blockSignals(True)
        self.cb_profile.clear()
        self.cb_profile.addItem(self.tr("(Ad-hoc)"), userData=None)
        for p in self._profiles:
            self.cb_profile.addItem(p.profile_name, userData=p)
        self.cb_profile.blockSignals(False)

    def _ensure_database_available(self) -> bool:
        if settings.value(f"{setting_block_default}/{setting_db_path}", ""):
            return True
        return self._show_settings()

    def _show_settings(self) -> bool:
        """
        Öffnet den Lizenzdialog modal.
        Persistenz / Vorbelegung der Felder folgt separat.
        """
        dlg = SettingsDialog(self)
        dlg.exec()
        if dlg.create_new:
            db_path: Path = Path(settings.value(f"{setting_block_default}/{setting_db_path}", ""))
            try:
                conn: Connection = create_connection(db_path)
                init_schema(conn, force_new=True)
            except Exception as e:
                logging.getLogger(__name__).info("%s", e)
                self._msg_box.setIcon(QMessageBox.Icon.Critical)
                self._msg_box.setText(
                    self.tr("Beim erstellen der Datenbank ist ein Fehler aufgetreten:\n\n{0}.").format(str(e)))
                self._msg_box.exec()
                return False
            finally:
                if conn: # type: ignore
                    conn.close()
            try:
                self._update_index()
            except Exception as e:
                logging.getLogger(__name__).info("%s", e)
                self._msg_box.setIcon(QMessageBox.Icon.Critical)
                self._msg_box.setText(
                    self.tr("Beim erzeugen der Einträge ist ein Fehler aufgetreten:\n\n{0}.").format(str(e)))
                self._msg_box.exec()
                return False
            return True
        return False

    def _show_licenses(self) -> None:
        from license_dialog import LicenseDialog
        dlg = LicenseDialog(self)
        dlg.exec()

    def _read_data(self) -> None:

        db_path: Path = Path(settings.value(f"{setting_block_default}/{setting_db_path}", ""))
        conn: Connection = create_connection(db_path)

        root_dir: Path = Path(settings.value(f"{setting_block_default}/{setting_root_dir}", ""))
        content_query: str = self.ed_where_content.toPlainText() # type: ignore
        filename_query: str = self.ed_where_filepath.toPlainText().replace(str(root_dir), "") # type: ignore
        query_strict: bool = "UND" in self.cb_logic.currentText()

        max_searchresults: int = int(settings.value(f"{setting_block_default}/{setting_max_searchresults}", 100))
        order_by, order_direction = self._current_sort_keys()
        
        self._clear_results()

        try:
            # Selektierte Datensätze (unter Berücksichtigung von Limit) ausgeben
            results, matches, docs = search_documents(
                conn, 
                content_query=content_query,  # type: ignore
                filename_query=filename_query, # type: ignore
                order_by = order_by,
                order_direction = order_direction,
                query_strict=query_strict, 
                limit=max_searchresults)
            for hit in results:
                row_idx: int = self._results_model.rowCount()
                self._results_model.insertRow(row_idx) # type: ignore[arg-type]

                item_name = QStandardItem(str(hit.file_name))
                item_path = QStandardItem(str(hit.path.replace(hit.file_name, '')))
                item_size = QStandardItem(formating.format_file_size(int(hit.size_bytes)))
                item_mtime = QStandardItem(formating.format_mtime(hit.modified_at))
                item_score = QStandardItem(f"{hit.score:.4f}")

                item_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item_score.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)        

                self._results_model.setItem(row_idx, 0, item_path)
                self._results_model.setItem(row_idx, 1, item_name)
                self._results_model.setItem(row_idx, 2, item_size)
                self._results_model.setItem(row_idx, 3, item_mtime)
                self._results_model.setItem(row_idx, 4, item_score)

            # --- Beschriftung der Ausgabetabelle aktualisieren
            beschriftung: str = self.tr("Su&chergebnisse ({0} angezeigt, {1} gefunden, {2} in Datenbank)").format(min(matches, max_searchresults), matches, docs)
            self.lbl_results.setText(beschriftung)

            # --- Fokus + erste Zeile auswählen, wenn Treffer vorhanden ---
            if matches > 0 and self._results_model.rowCount() > 0:
                self.tbl_results.setFocus()
                first_index = self._results_model.index(0, 0)
                self.tbl_results.setCurrentIndex(first_index)
                self.tbl_results.selectRow(0)
        except Exception as e:
            logging.getLogger(__name__).info("%s", e)
            self._msg_box.setIcon(QMessageBox.Icon.Critical)
            self._msg_box.setText(self.tr("Bei der Suche nach Dateien ist ein Fehler aufgetreten."))
            self._msg_box.setInformativeText(
                self.tr("Bitte ändern Sie die Suchkriterien und versuchen Sie es noch einmal."))
            self._msg_box.exec()
        finally:
            conn.close()

    def _restore_window_state(self) -> None:
        """Fenstergeometrie und -status aus QSettings laden."""

        geometry: QByteArray | None = settings.value(
            f"{setting_block_mainWindow}/{setting_geometry}",
            None,
            type=QByteArray
        )
        window_state: QByteArray | None = settings.value(
            f"{setting_block_mainWindow}/{setting_windowState}",
            None,
            type=QByteArray
        )

        if geometry is not None and not geometry.isEmpty():
            self.restoreGeometry(geometry)
        if window_state is not None and not window_state.isEmpty():
            self.restoreState(window_state)

        profile_str: str = settings.value(f"{setting_block_mainWindow}/{setting_profile}")
        profile = int(profile_str) if str(profile_str).isdigit() else 0
        profile = profile if profile < self.cb_profile.count() else 0
        self.cb_profile.setCurrentIndex(profile)

        where_content: str = settings.value(f"{setting_block_mainWindow}/{setting_search_in_text}")
        self.ed_where_content.setPlainText(where_content) # type: ignore

        where_path: str = settings.value(f"{setting_block_mainWindow}/{setting_search_in_path}")
        self.ed_where_filepath.setPlainText(where_path) # type: ignore

    def _save_window_state(self) -> None:
        """Fenstergeometrie und -status in QSettings speichern."""
        geometry: QByteArray = self.saveGeometry()
        window_state: QByteArray = self.saveState()
        settings.setValue(f"{setting_block_mainWindow}/{setting_geometry}", geometry)
        settings.setValue(f"{setting_block_mainWindow}/{setting_windowState}", window_state)
        settings.setValue(f"{setting_block_mainWindow}/{setting_profile}", self.cb_profile.currentIndex())
        settings.setValue(f"{setting_block_mainWindow}/{setting_search_in_text}", self.ed_where_content.toPlainText()) # type: ignore
        settings.setValue(f"{setting_block_mainWindow}/{setting_search_in_path}", self.ed_where_filepath.toPlainText()) # type: ignore
    
        settings.sync()

    def _make_action(self, text: str, slot: Callable[[], None], shortcut: str | None = None) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot) # type: ignore[arg-type]
        return act

    def _update_index(self):
        
        # Mehrfachstart verhindern
        if self._index_thread and self._index_thread.is_alive():
            self._msg_box.setText(self.tr("Indexierung läuft bereits."))
            self._msg_box.exec()
            return

        db_path: Path = Path(settings.value(f"{setting_block_default}/{setting_db_path}", ""))
        root_dir: Path = Path(settings.value(f"{setting_block_default}/{setting_root_dir}", ""))
        max_file_size: int = int(settings.value(f"{setting_block_default}/{setting_max_index_file_size_bytes}", DEFAULT_MAX_INDEX_FILE_SIZE_BYTES))

        if not db_path or not root_dir:
            self._msg_box.setText(self.tr("Datenbankpfad oder Wurzelverzeichnis nicht konfiguriert."))
            self._msg_box.exec()
            return

        # GUI vorbereiten
        self._statusbar.showMessage(self.tr("Indexierung gestartet …"))
        self._index_progress.setVisible(True)
        self._index_progress.setMinimum(0)
        self._index_progress.setMaximum(0)  # noch kein Total bekannt

        def worker() -> None:
            try:
                conn: Connection = create_connection(db_path)
                update_index(
                    conn=conn,
                    root=root_dir,
                    max_file_size=max_file_size,
                    progress_cb=self._index_queue.put,  # Queue als Callback
                )
            except Exception as ex:
                self._index_queue.put(("error", str(ex)))
            finally:
                conn.close() # type: ignore
                self._index_queue.put(("finished", None))

        self._index_thread = threading.Thread(target=worker, daemon=True)
        self._index_thread.start()

    def _create_actions(self) -> None:
        self.act_search = self._make_action(self.tr("&Suchen"), self.on_search_triggered, "F3")
        self.act_reset = self._make_action(self.tr("Z&urücksetzen"), self.on_reset_triggered)
        self.act_update_index = self._make_action(self.tr("&Index aktualisieren"), self.on_update_index_triggered, "F5")
        self.act_copy_path = self._make_action(self.tr("Dateipfad in &Zwischenablage"), self.on_copy_path_triggered, "Ctrl+Shift+c")
        self.act_open_seleced_file = self._make_action(
            self.tr("&Datei öffnen"), self.on_open_selected_file_triggered, "Ctrl+o"
        )
        self.act_delete_seleced_file = self._make_action(
            self.tr("Datei &löschen"), self.on_delete_selected_file_triggered, "Del"
        )
        self.act_profile_save = self._make_action(
            self.tr("Profil &speichern"), self.on_profile_save_triggered, "Ctrl+S"
        )
        self.act_profile_save_as = self._make_action(
            self.tr("Profil speichern &unter…"), self.on_profile_save_as_triggered, "Ctrl+U"
        )
        self.act_profile_delete = self._make_action(
            self.tr("Profil &löschen"), self.on_profile_delete_triggered
        )
        self.act_quit = self._make_action(self.tr("&Beenden"), self.on_quit_triggered, "Ctrl+Q")
        self.act_show_setting = self._make_action(
            self.tr("&Einstellungen"), self.on_show_settings, "F2"
        )
        self.act_show_licenses = self._make_action(
            self.tr("&Open-Source-Lizenzen"), self.on_show_licenses
        )

        # --- Sortier-Actions ---
        self.sort_columns = [
            ("path",        self.tr("&Pfad")),
            ("file_name",   self.tr("Datei&name")),
            ("size_bytes",  self.tr("&Größe")),
            ("modified_at", self.tr("Geändert &am")),
            ("score",       self.tr("&Relevanz")),
        ]
        self.sort_action_group = QActionGroup(self) # type: ignore
        self.sort_action_group.setExclusive(True) # type: ignore

        self.sort_actions: dict[tuple[str, str], QAction] = {}

        for col_key, col_label in self.sort_columns:
            for ord_key, ord_label in [("asc", self.tr("Aufsteigend")), ("desc", self.tr("Absteigend"))]:
                action = self._make_action(
                    f"{col_label} – {ord_label}",
                    lambda checked=False: self._read_data(),  # type: ignore
                )
                action.setCheckable(True)
                action.setData((col_key, ord_key))
                self.sort_action_group.addAction(action)  # type: ignore
                self.sort_actions[(col_key, ord_key)] = action

        # Standardsortierung
        self.sort_actions[("score", "desc")].setChecked(True)        

    def _poll_index_queue(self):
        try:
            while True:
                msg = self._index_queue.get_nowait()
                kind = msg[0]

                if kind == "start":
                    self._statusbar.showMessage(self.tr("Indexierung läuft …"))

                elif kind == "progress":
                    # msg = ("progress", checked_files, processed_files, total_hint)
                    _, checked, processed, total = msg
                    if total is not None and total > 0:
                        self._index_progress.setMaximum(total)
                        self._index_progress.setValue(checked)
                    self._statusbar.showMessage(
                        self.tr("Indexierung: geprüft={0}, indexiert={1}").format(checked, processed)
                    )

                elif kind == "log":
                    _, text = msg
                    self._statusbar.showMessage(text)

                elif kind == "error":
                    _, text = msg
                    self._index_progress.setVisible(False)
                    self._statusbar.showMessage(self.tr("Indexierung: Fehler"))
                    self._msg_box.setText(self.tr("Fehler bei der Indexierung:\n{0}").format(text))
                    self._msg_box.exec()

                elif kind == "finished":
                    self._index_progress.setVisible(False)
                    self._statusbar.showMessage(self.tr("Indexierung abgeschlossen."))
        except queue.Empty:
            pass 
#endregion 

### Part 3

#region Create UI
    def _create_menus_and_toolbar(self) -> None:
        menubar = QMenuBar(self)
        self.setMenuBar(menubar)

        menu_file = menubar.addMenu(self.tr("&Datei"))
        menu_file.addAction(self.act_profile_save) # type: ignore[arg-type]
        menu_file.addAction(self.act_profile_save_as) # type: ignore[arg-type]
        menu_file.addAction(self.act_profile_delete) # type: ignore[arg-type]
        menu_file.addSeparator()  # type: ignore[arg-type]
        menu_file.addAction(self.act_open_seleced_file) # type: ignore[arg-type]
        menu_file.addAction(self.act_delete_seleced_file) # type: ignore[arg-type]
        menu_file.addSeparator()  # type: ignore[arg-type]
        menu_file.addAction(self.act_quit) # type: ignore[arg-type]

        menu_search = menubar.addMenu(self.tr("&Suche"))
        menu_search.addAction(self.act_search) # type: ignore[arg-type]
        menu_search.addAction(self.act_reset) # type: ignore[arg-type]
        menu_sort = menu_search.addMenu(self.tr("S&ortierung")) # type: ignore
        for col_key, col_label in self.sort_columns:
            col_menu = menu_sort.addMenu(col_label) # type: ignore
            col_menu.addAction(self.sort_actions[(col_key, "asc")])   # type: ignore[arg-type]
            col_menu.addAction(self.sort_actions[(col_key, "desc")])  # type: ignore[arg-type]
        menu_search.addAction(self.act_update_index) # type: ignore[arg-type]
        menu_search.addAction(self.act_copy_path) # type: ignore[arg-type]
        menu_search.addSeparator() # type: ignore[arg-type]

        menu_help = menubar.addMenu(self.tr("&Hilfe"))
        menu_help.addAction(self.act_show_setting) # type: ignore[arg-type]
        menu_help.addAction(self.act_show_licenses) # type: ignore[arg-type]

        toolbar = QToolBar(self.tr("Hauptwerkzeuge"), self)
        self.addToolBar(toolbar)
        toolbar.setMovable(False)
        toolbar.addAction(self.act_search) # type: ignore[arg-type]
        toolbar.addAction(self.act_reset) # type: ignore[arg-type]
        toolbar.addAction(self.act_open_seleced_file) # type: ignore[arg-type]
        toolbar.addSeparator() # type: ignore[arg-type]

    def _create_statusbar(self) -> None:
        status = QStatusBar(self)
        self.setStatusBar(status)
        self._statusbar = status
        status.showMessage(self.tr("Bereit"))

        # NEU: Progressbar in der Statusbar
        self._index_progress = QProgressBar(self)
        self._index_progress.setMinimum(0)
        self._index_progress.setMaximum(0)      # erst mal "unbestimmt"
        self._index_progress.setVisible(False)  # nur bei Indexierung zeigen
        status.addPermanentWidget(self._index_progress)

    def _set_tab_order(self):
        self.setTabOrder(self.cb_profile, self.ed_where_content) # type: ignore
        self.setTabOrder(self.ed_where_content, self.ed_where_filepath) # type: ignore
        self.setTabOrder(self.ed_where_filepath, self.cb_logic) # type: ignore
        self.setTabOrder(self.cb_logic, self.tbl_results)

    # === Zentrales UI =====================================================

    def _create_central_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        main_layout = QVBoxLayout()
        central.setLayout(main_layout)

        # Profilzeile
        profile_layout = QHBoxLayout()
        lbl_profile = QLabel(self.tr("&Profile:"))
        lbl_profile.setStyleSheet("font-weight: bold;")
        self.cb_profile = QComboBox()
        self.cb_profile.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed)
        self.cb_profile.currentIndexChanged.connect(self.on_profile_changed) # type: ignore[arg-type]
        lbl_profile.setBuddy(self.cb_profile)

        profile_layout.addWidget(lbl_profile)
        profile_layout.addWidget(self.cb_profile, stretch=1)
        profile_layout.addSpacing(20)

        main_layout.addLayout(profile_layout)

        # Suchbereich (Stack)
        self.search_stack = QStackedWidget()
        self.search_page = self._build_search_page()
        self.search_stack.addWidget(self.search_page)
        main_layout.addWidget(self.search_stack)

        # Splitter: Ergebnisse / Details
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        # Container für Label + Tabelle
        results_container = QWidget()
        results_layout = QVBoxLayout(results_container)
        results_layout.setContentsMargins(0, 0, 0, 0)

        self.lbl_results = QLabel("")
        self.lbl_results.setStyleSheet("font-weight: bold;")
        results_layout.addWidget(self.lbl_results)

        self.tbl_results = QTableView()
        self.tbl_results.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding)
        self.lbl_results.setBuddy(self.tbl_results)
        self.lbl_results.setText(self.tr("Suchergebnisse (leer)"))
        self.tbl_results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_results.doubleClicked.connect(self.on_result_activated) # type: ignore[arg-type]
        self.tbl_results.activated.connect(self.on_result_activated) # type: ignore[arg-type]
        self.tbl_results.setStyleSheet("QTableView { border: 1px solid gray; }")
        
        self._results_model: QStandardItemModel = QStandardItemModel(self)
        self._setup_results_model()
        self.tbl_results.setModel(self._results_model)
        self._init_results_view()
        
        results_layout.addWidget(self.tbl_results)

        splitter.addWidget(results_container)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        main_layout.addWidget(splitter, stretch=1)

    def _init_results_view(self) -> None:
        """Standard-Einstellungen und gespeicherten Header-Status anwenden."""
        header: QHeaderView = cast(QHeaderView, self.tbl_results.horizontalHeader())

        # sinnvolle Startbreiten (nur Default, wird durch restoreState überschrieben)
        header.resizeSection(0, 250)  # Dateiname
        header.resizeSection(1, 400)  # Pfad
        header.resizeSection(2, 100)  # Größe
        header.resizeSection(3, 160)  # Geändert am
        header.resizeSection(4, 100)  # Relevanz

        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)

        self._restore_results_header_state()
#endregion 

#region Handler 
    def closeEvent(self, event: QEvent) -> None: # type: ignore[override]
        self._save_results_header_state()
        self._save_window_state()
        super().closeEvent(event) # type: ignore[arg-type]

    def on_copy_path_triggered(self) -> None:
        p = self._get_selected_file_path()
        if p and p.is_file():
            self.app.clipboard().setText(str(p)) # type: ignore
        else:
            self._display_error_no_file_selected(self.tr("Dateipfad kann nicht in Zwischenablage kopiert werden."))

    def on_show_settings(self) -> None:
        self._show_settings()

    def on_show_licenses(self) -> None:
        self._show_licenses()

    def on_search_triggered(self):
        self._read_data()
        
    def on_result_activated(self, index: QModelIndex) -> None:
        if not index.isValid():
            self._display_error_no_file_selected(self.tr("Datei kann nicht ermittelt werden."))
            return
        self.act_open_seleced_file.trigger()
                
    def on_open_selected_file_triggered(self, checked: bool = False) -> None:
        p = self._get_selected_file_path()
        if p and p.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        else:
            self._display_error_no_file_selected(self.tr("Datei kann nicht geöffnet werden."))

    def on_delete_selected_file_triggered(self, checked: bool = False) -> None:
        p = self._get_selected_file_path()
        if p and p.is_file():
            mb = self._msg_box
            mb.setText(self.tr("Soll die gewählte Datei tatsächlich vom Datenträger (Speichermedium) gelöscht werden?"))
            mb.setInformativeText("")
            mb.setIcon(QMessageBox.Icon.Question)
            mb.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if mb.exec() == QMessageBox.StandardButton.Yes:
                row = self._get_selected_row()
                if row is not None:
                    try:
                        p.unlink()
                        mb.setText(self.tr("Datei wurde vom Datenträger (Speichermedium) gelöscht."))
                        mb.setInformativeText("Datei bleibt in Docu-Assistant gelistet bis der Index aktualisiert wird (F5).")
                        mb.setIcon(QMessageBox.Icon.Information)
                        mb.setStandardButtons(QMessageBox.StandardButton.Ok)
                        mb.exec()
                    except OSError as e:
                        self._display_error_no_file_selected(
                            self.tr("Datei konnte nicht gelöscht werden: {}").format(e)
                        )
                        return
        else:
            self._display_error_no_file_selected(self.tr("Datei kann nicht gelöscht werden."))

    def on_reset_triggered(self):
        mb = self._msg_box
        mb.setText(self.tr("Sollen die Suchdefinitonen zurückgesetzt werden?"))
        mb.setInformativeText("")
        mb.setIcon(QMessageBox.Icon.Question)
        mb.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if mb.exec() == QMessageBox.StandardButton.Yes:
            self.cb_profile.setCurrentIndex(0)
            self.ed_where_content.setPlainText("")
            self.ed_where_filepath.setPlainText("")
            self.cb_logic.setCurrentIndex(0)

    def on_update_index_triggered(self):
        self._update_index()

    def on_profile_save_triggered(self):
        idx = self.cb_profile.currentIndex()
        data = self.cb_profile.itemData(idx)

        if data is None:
            # (Ad-hoc) → wie „Speichern unter…"
            self.on_profile_save_as_triggered()
            return

        old_profile: SearchProfile = data
        new_profile = self._collect_profile_from_ui(old_profile.profile_name)

        # im internen Array ersetzen
        for i, p in enumerate(self._profiles):
            if p.profile_name == old_profile.profile_name:
                self._profiles[i] = new_profile
                break

        save_profiles(self._profiles)
        self._init_profile_combobox()
        self.cb_profile.setCurrentIndex(
            self.cb_profile.findText(new_profile.profile_name)
        )
        
    def on_profile_save_as_triggered(self):
        profil_name, ok = QInputDialog.getText(
            self, self.tr("Profil speichern unter"), self.tr("Profilname:")
        )
        if not ok or not profil_name.strip():
            return
        profil_name = profil_name.strip()

        # ggf. nachfragen, wenn Name schon existiert
        for p in self._profiles:
            if p.profile_name == profil_name:
                mb = self._msg_box
                mb.setText(self.tr("Profil '{0}' existiert bereits. Überschreiben?").format(profil_name))
                mb.setInformativeText("")
                mb.setIcon(QMessageBox.Icon.Question)
                mb.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if self._msg_box.exec() != QMessageBox.StandardButton.Yes:
                    return
                break
    
        profile = self._collect_profile_from_ui(profil_name)
        # ersetzen oder anhängen
        for i, p in enumerate(self._profiles):
            if p.profile_name == profil_name:
                self._profiles[i] = profile
                break
        else:
            self._profiles.append(profile)

        save_profiles(self._profiles)
        self._init_profile_combobox()
        self.cb_profile.setCurrentIndex(
            self.cb_profile.findText(profil_name)
        )

    def on_profile_delete_triggered(self):
        idx = self.cb_profile.currentIndex()
        data = self.cb_profile.itemData(idx)
        if data is None:
            return  # (Ad-hoc) nicht löschbar

        profile: SearchProfile = data

        mb = self._msg_box
        mb.setText(self.tr("Profil '{0}' löschen?").format(profile.profile_name))
        mb.setInformativeText("")
        mb.setIcon(QMessageBox.Icon.Question)
        mb.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if mb.exec() == QMessageBox.StandardButton.Yes:
            self._profiles = [p for p in self._profiles if p.profile_name != profile.profile_name]
            save_profiles(self._profiles)
            self._init_profile_combobox()
            self.cb_profile.setCurrentIndex(0)  # (Ad-hoc)

    def on_profile_changed(self, index: int):
        data = self.cb_profile.itemData(index)
        if data is None:
            # (Ad-hoc) → Felder unverändert lassen oder zurücksetzen
            return
        profile: SearchProfile = data
        # Beispiel: nur Expertenmodus gezeigt
        self.ed_where_content.setPlainText(profile.fts_match) # type: ignore
        self.ed_where_filepath.setPlainText(profile.path_where) # type: ignore
        self.cb_logic.setCurrentText(
            self.tr("UND") if profile.logic == "AND" else self.tr("ODER")
        )
        
    def on_quit_triggered(self):
        self.close()

#endregion

### Part 4

#region Start App
def _map_to_supported(lang: Optional[str]) -> str:
    logger = logging.getLogger(__name__)

    if not lang:
        return "en"

    lang = lang.lower()

    if lang in SUPPORTED:
        return lang

    return "en"

def _extract_lang_code(locale_value: str) -> Optional[str]:
    if not locale_value:
        return None

    primary = locale_value.split(":")[0].strip()
    primary = primary.split(".")[0]
    primary = primary.split("@")[0]
    primary = primary.replace("-", "_")
    lang = primary.split("_")[0].strip().lower()

    return lang or None

def _get_linux_ui_language() -> str:
    for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(key, "")
        lang = _extract_lang_code(value)

        if lang:
            mapped = _map_to_supported(lang)
            return mapped

    return "en"

def _get_windows_ui_language() -> Optional[str]:
    try:
        kernel32 = ctypes.windll.kernel32 # type: ignore
        lang_id = kernel32.GetUserDefaultUILanguage() # type: ignore

        buf = ctypes.create_unicode_buffer(85)
        result = kernel32.LCIDToLocaleName(lang_id, buf, len(buf), 0) # type: ignore

        if result > 0 and buf.value:
            return buf.value

    except Exception:
        logger = logging.getLogger(__name__)
        logger.exception("_get_windows_ui_language(): Fehler")

    return None

def _get_windows_language() -> str:
    ui_locale = _get_windows_ui_language()

    lang = _extract_lang_code(ui_locale or "")

    if lang:
        mapped = _map_to_supported(lang)
        return mapped

    ql = QLocale.system()

    if ql.language() == QLocale.Language.German:
        return "de"
    if ql.language() == QLocale.Language.Spanish:
        return "es"

    return "en"

def get_target_locale() -> str:
    if sys.platform == "win32":
        result = _get_windows_language()
        return result

    result = _get_linux_ui_language()
    return result

def global_exception_hook(exc_type, exc_value, exc_tb): # type: ignore
    traceback.print_exception(exc_type, exc_value, exc_tb) # type: ignore
    sys.__excepthook__(exc_type, exc_value, exc_tb) # type: ignore

def log_windows_ui_language() -> None:
    logger = logging.getLogger(__name__)

    if sys.platform != "win32":
        return

    try:
        kernel32 = ctypes.windll.kernel32
        lang_id = kernel32.GetUserDefaultUILanguage()
        buf = ctypes.create_unicode_buffer(85)
        result = kernel32.LCIDToLocaleName(lang_id, buf, len(buf), 0)
    except Exception:
        logger = logging.getLogger(__name__)
        logger.exception("Fehler beim Ermitteln der Windows-UI-Sprache")

def load_translation(app, locale_code: str) -> bool: # type: ignorez
    if locale_code == "de":
        return True  # Standardsprache, kein .qm nötig

    base_dir = Path(__file__).resolve().parent.parent
    translations_dir = base_dir / "src" / "translations"

    if not translations_dir.exists():
        translations_dir = base_dir / "_internal" / "translations"

    qm_file = translations_dir / f"app_{locale_code}.qm"

    if not qm_file.exists():
        logger = logging.getLogger(__name__)
        logger.warning(f"⚠ Übersetzungsdatei fehlt: {qm_file}")
        return False

    translator = QTranslator()

    if not translator.load(str(qm_file)):
        logger = logging.getLogger(__name__)
        logger.warning(f"⚠ Übersetzung konnte nicht geladen werden: {qm_file}")
        return False

    app.installTranslator(translator) # type: ignore
    app._translator = translator  # Referenz behalten, wichtig
    return True

def main():
    
    sys.excepthook = global_exception_hook
    
    initialize_logging()
    
    locale.setlocale(locale.LC_TIME, "")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("res/docu_assistant.png"))

    # ── Sprache ermitteln ────────────────────────────────────
    log_windows_ui_language()
    
    locale_code = os.environ.get("FORCE_LOCALE", get_target_locale())

    # ── Qt-eigene Strings übersetzen ("OK", "Cancel" …) ─────
    qt_translator = QTranslator()
    qt_tr_path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if qt_translator.load(f"qtbase_{locale_code}", qt_tr_path):
        app.installTranslator(qt_translator)

    if not load_translation(app, locale_code):
        logger.warning(f"⚠ Übersetzung für '{locale_code}' nicht gefunden in {translations_dir}")

    # ── Fenster ──────────────────────────────────────────────
    win = MainWindow()
    win.show()

    app.setStyleSheet("""
        QMainWindow {
            background-color: #b3b5df;
        }
    """)

    if not win.init_ok:
        return 1

    sys.exit(app.exec())

if __name__ == "__main__":
    import sys
    try:
        sys.exit(main())
    except:
        pass
#endregion