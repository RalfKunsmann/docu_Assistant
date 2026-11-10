# settings_dialog.py

from __future__ import annotations
import locale

from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
    QFileDialog,
    QMessageBox,
)

from general import (
    setting_block_default, setting_db_path, setting_root_dir, setting_max_searchresults, setting_max_index_file_size_bytes,
    settings, DEFAULT_MAX_INDEX_FILE_SIZE_BYTES, DATABASE_FILENAME
)

class SettingsDialog(QDialog):
    """
    Dialog zur Anzeige / Änderung der wichtigsten Einstellungen.

    Nur UI-Definition; Persistenz / Auswahl-Dialoge folgen später.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Einstellungen"))

        self._create_widgets()
        self._create_layout()
        self._connect_signals()
        self.load_settings()

        self.setModal(True)

        self.resize(600, 150)
        
        self.create_new = False
        
    # ------------------------------------------------------------------ UI
    def load_settings(self) -> None:
        """Lädt die aktuellen Einstellungen aus QSettings in die UI."""
        # 1) Root-Verzeichnis
        root_dir: str = settings.value(
            f"{setting_block_default}/{setting_root_dir}",
            "",
        )
        self._orig_root_dir = str(root_dir or "")
        self.edit_root_dir.setText(self._orig_root_dir)
                                   
        # 2) DB-Pfad
        db_path: str = settings.value(
            f"{setting_block_default}/{setting_db_path}",
            "",
        )
        self._orig_db_path = str(Path(db_path).parent or "")
        self.edit_db_path.setText(self._orig_db_path)

        # 3) Max. Index-Dateigröße (Bytes)
        max_index_size: str = settings.value(
            f"{setting_block_default}/{setting_max_index_file_size_bytes}",
            DEFAULT_MAX_INDEX_FILE_SIZE_BYTES,
        )
        try:
            self._orig_max_index_size = int(max_index_size) / 1024
        except (TypeError, ValueError):
            self._orig_max_index_size = DEFAULT_MAX_INDEX_FILE_SIZE_BYTES / 1024
        self.edit_max_index_size.setText(str(int(self._orig_max_index_size)))

        # 4) Max. Anzahl Suchergebnisse
        max_results = settings.value(
            f"{setting_block_default}/{setting_max_searchresults}",
            100,
        )
        try:
            self._orig_max_results = int(max_results)
        except (TypeError, ValueError):
            self._orig_max_results = 100
        self.edit_max_results.setText(str(self._orig_max_results))

    def _create_widgets(self) -> None:
        # 1) Root-Verzeichnis
        self.label_root_dir = QLabel(self.tr("Verzeichnis (inkl. Unterverzeichnisse) das indexiert wird"))
        self.edit_root_dir = QLineEdit()
        self.edit_root_dir.setReadOnly(True)
        self.label_root_dir.setBuddy(self.edit_root_dir)
        self.button_root_dir = QPushButton(self.tr("&Wählen"))

        # 2) DB-Pfad
        self.label_db_path = QLabel(self.tr("Speicherort für indexierte Dateiinhalte"))
        self.edit_db_path = QLineEdit()
        self.edit_db_path.setReadOnly(True)
        self.button_db_path = QPushButton(self.tr("W&ählen"))

        # 3) Maximale Index-Dateigröße (Bytes)
        self.label_max_index_size = QLabel(self.tr("&Maximale Dateigröße für Index KB (empfohlen: 50.000 bis 500.000)"))
        self.edit_max_index_size = QLineEdit()
        self.edit_max_index_size.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.edit_max_index_size.setValidator(QIntValidator(0, 2_000_000_000, self))
        self.label_max_index_size.setBuddy(self.edit_max_index_size)

        # 4) Maximale Trefferanzahl
        self.label_max_results = QLabel(self.tr("Ma&ximale Anzahl Suchergebnisse (empfohlen: 10 bis 100)"))
        self.edit_max_results = QLineEdit()
        self.edit_max_results.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.edit_max_results.setValidator(QIntValidator(1, 1_000_000, self))
        self.label_max_results.setBuddy(self.edit_max_results)

        # OK / Abbrechen
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )

        # Beschriftungen + Shortcuts für OK / Abbrechen
        btn_ok = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        if btn_ok is not None:
            btn_ok.setText(self.tr("&Speichern"))
            btn_ok.setDefault(True)

        btn_cancel = self.button_box.button(QDialogButtonBox.StandardButton.Cancel)
        if btn_cancel is not None:
            btn_cancel.setText(self.tr("A&bbrechen"))
            btn_cancel.setAutoDefault(False)

    def _create_layout(self) -> None:
        layout = QGridLayout(self)

        row = 0
        # Root-Verzeichnis
        layout.addWidget(self.label_root_dir, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.edit_root_dir, row, 0)
        layout.addWidget(self.button_root_dir, row, 1)

        row += 1
        # DB-Pfad
        layout.addWidget(self.label_db_path, row, 0, 1, 2)  # Label über beide Spalten
        row += 1
        layout.addWidget(self.edit_db_path, row, 0)
        layout.addWidget(self.button_db_path, row, 1)

        row += 1
        # Max. Indexgröße
        layout.addWidget(self.label_max_index_size, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.edit_max_index_size, row, 0, 1, 1)  # Feld über beide Spalten

        row += 1
        # Max. Ergebnisse
        layout.addWidget(self.label_max_results, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.edit_max_results, row, 0, 1, 1)

        row += 1
        # Button-Leiste
        layout.addWidget(self.button_box, row, 0, 1, 1)

        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        layout.setRowStretch(row + 1, 1)

    def _connect_signals(self) -> None:
        self.button_box.accepted.connect(self.accept)  # type: ignore[arg-type]
        self.button_box.rejected.connect(self.reject)  # type: ignore[arg-type]

        self.button_db_path.clicked.connect(self._on_select_db_path)  # type: ignore[arg-type]
        self.button_root_dir.clicked.connect(self._on_select_root_dir)  # type: ignore[arg-type]

    # ------------------------------------------------------------------ Slots (Platzhalter – Logik später)
    def _on_select_db_path(self) -> None:
        """
        Dateiauswahldialog für die DB-Datei.
        """
        current_text = self.edit_db_path.text().strip()
        initial_dir = ""

        if current_text:
            p = Path(current_text).expanduser()
            if p.is_file():
                initial_dir = str(p.parent)
            elif p.is_dir():
                initial_dir = str(p)

        # Filter ggf. anpassen
        selected_path = QFileDialog.getExistingDirectory(
            self,
            self.tr("Verzeichnis wählen"),
            initial_dir,
        )

        if selected_path:
            self.edit_db_path.setText(selected_path)
            self.db_path_changed = initial_dir != selected_path

    def _on_select_root_dir(self) -> None:
        """
        Verzeichnisauswahldialog für das Wurzelverzeichnis.
        """
        current_text = self.edit_root_dir.text().strip()
        initial_dir = ""

        if current_text:
            p = Path(current_text).expanduser()
            if p.is_dir():
                initial_dir = str(p)
            elif p.parent.is_dir():
                initial_dir = str(p.parent)

        selected_path = QFileDialog.getExistingDirectory(
            self,
            self.tr("Verzeichnis wählen"),
            initial_dir,
        )

        if selected_path:
            self.edit_root_dir.setText(selected_path)
            self.root_dir_changed = initial_dir != selected_path

    def accept(self) -> None:
        conv = locale.localeconv()
        thousands_sep = conv['thousands_sep']  # z.B. '.'
        """Validiert Eingaben, setzt Change-Flags und speichert in QSettings."""
        db_path = self.edit_db_path.text().strip()
        root_dir = self.edit_root_dir.text().strip()
        max_index_size_txt = self.edit_max_index_size.text().strip().replace(thousands_sep, "")
        max_results_txt = self.edit_max_results.text().strip()

        self.root_dir_changed = (root_dir != self._orig_root_dir)
        self.db_path_changed = (db_path != self._orig_db_path)
        self.max_index_size_changed = (int(max_index_size_txt) != int(self._orig_max_index_size))
        self.max_results_changed = (int(max_results_txt) != self._orig_max_results)
        
        # 1) keine leeren Felder
        if not db_path or not root_dir or not max_index_size_txt or not max_results_txt:
            QMessageBox.warning(
                self,
                self.tr("Eingabefehler"),
                self.tr("Bitte definieren Sie Ihre Einstellungen."),
            )
            return

        # 2) Konvertierung für numerische Felder (Validator sollte das i.d.R. schon garantieren)
        try:
            max_index_size = int(max_index_size_txt) #* 1024
            max_results = int(max_results_txt)
        except ValueError:
            QMessageBox.warning(
                self,
                self.tr("Eingabefehler"),
                self.tr("Bitte geben Sie gültige Zahlenwerte ein."),
            )
            return

        # 3) Wurden die Pfade geändert, entscheiden, ob neu einlesen erforderlich
        if self.db_path_changed or self.root_dir_changed:
            create_new: bool = not self._orig_db_path and not self._orig_root_dir
            if create_new:
                self.create_new = True
                QMessageBox.information(
                    self,
                    self.tr("Einstellungen"),
                    self.tr("Im Anschluss wird das Verzeichnis {0} ausgewertet.\nDas kann einige Zeit in anspruch nehmen.").format(root_dir),
                )
            else:
                reply = QMessageBox.question(
                    self,
                    self.tr("Einstellungen"),
                    self.tr("Im Anschluss wird das Verzeichnis '{0}' ausgewertet. Das kann einige Zeit in anspruch nehmen.\nMöchten Sie den Vorgang fortsetzen?").format(root_dir),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.Yes: # type: ignore[arg-type]
                    self.create_new = True
                else:
                    return

        # 4) In QSettings speichern
        settings.setValue(f"{setting_block_default}/{setting_db_path}", Path(db_path) / DATABASE_FILENAME)
        settings.setValue(f"{setting_block_default}/{setting_root_dir}", root_dir)
        settings.setValue(
            f"{setting_block_default}/{setting_max_index_file_size_bytes}",
            max_index_size * 1024,
        )
        settings.setValue(
            f"{setting_block_default}/{setting_max_searchresults}",
            max_results,
        )
        settings.sync()

        super().accept()
