# license_dialog.py
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QPlainTextEdit, QPushButton, QWidget
)

# Mapping: Anzeigename → Dateiname im licenses/-Ordner
LICENSE_FILES: dict[str, str] = {
    "PySide6 / Qt (LGPL v3)":    "LGPL-3.0.txt",
    "pypdf (BSD-3-Clause)":      "BSD-3-Clause_pypdf.txt",
    "python-docx (MIT)":         "MIT_python-docx.txt",
    "python-pptx (MIT)":         "MIT_python-pptx.txt",
    "openpyxl (MIT)":            "MIT_openpyxl.txt",
    "odfpy (Apache 2.0)":        "Apache-2.0_odfpy.txt",
    "sqlparse (BSD-3-Clause)":   "BSD-3-Clause_sqlparse.txt",
    "Python (PSF License)":      "PSF-License.txt",
}

QT_SOURCE_URLS: dict[str, str] = {
    "Qt":      "https://code.qt.io/cgit/qt/qtbase.git/",
    "PySide6": "https://code.qt.io/cgit/pyside/pyside-setup.git/",
}

class LicenseDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Open-Source-Lizenzen"))
        self.resize(700, 500)
        self.setModal(True)

        base_dir = Path(__file__).resolve().parent.parent
        licenses_dir = base_dir / "licenses"
        if not licenses_dir.exists():
            fallback_dir = base_dir / "_internal" / "licenses"
            if fallback_dir.exists():
                licenses_dir = fallback_dir
        self._licenses_dir = licenses_dir
        
        # --- Widgets ---
        self._combo = QComboBox()
        self._combo.addItems(list(LICENSE_FILES.keys()))

        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)

        self._btn_close = QPushButton(self.tr("&Schließen"))

        # --- Layout ---
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(self.tr(
            "Diese Anwendung verwendet Open-Source-Bibliotheken."
        )))

        # LGPL-Compliance: Punkte 2 + 3
        lgpl_info = QLabel(self.tr(
            '<br><b>Hinweis zu LGPL (PySide6 / Qt):</b><br>'
            'Sie dürfen die mitgelieferten Qt-Bibliotheken (.dll/.so) '
            'durch eigene LGPL-kompatible Versionen ersetzen.</b><br>'
            'Der Quellcode ist unter <a href="{qt}">Qt</a> und <a href="{pyside}">PySide6</a> verfügbar.</b><br>'
        ).format(
            qt=QT_SOURCE_URLS["Qt"],
            pyside=QT_SOURCE_URLS["PySide6"],
        ))
        lgpl_info.setOpenExternalLinks(True)
        lgpl_info.setWordWrap(True)
        lgpl_info.setTextFormat(Qt.RichText) # type: ignore
        layout.addWidget(lgpl_info)

        layout.addWidget(QLabel(self.tr(
            "Lizenzbedingungen der Open-Source-Bibliotheken:"
        )))
        layout.addWidget(self._combo)
        layout.addWidget(self._text, stretch=1)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(self._btn_close)
        layout.addLayout(btn_layout)

        # --- Signals ---
        self._combo.currentTextChanged.connect(self._load_license)
        self._btn_close.clicked.connect(self.accept)

        # Ersten Eintrag laden
        self._load_license(self._combo.currentText())

    def _load_license(self, display_name: str) -> None:
        filename = LICENSE_FILES.get(display_name, "")
        path = self._licenses_dir / filename
        if path.is_file():
            self._text.setPlainText(path.read_text(encoding="utf-8"))
        else:
            self._text.setPlainText(
                self.tr("Lizenzdatei nicht gefunden: {0}").format(str(path))
            )