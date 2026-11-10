# setup.py

from PySide6.QtCore import QSettings
from general import organisation, application, setting_block_default, setting_db_path, setting_root_dir

def main() -> None:
    settings: QSettings = QSettings(organisation, application)
    settings.setValue(f"{setting_block_default}/{setting_db_path}", "/home/ralfkuns/mnt/daten/Datenbanken/docu_assistant/file_index.sqlite3")
    settings.setValue(f"{setting_block_default}/{setting_root_dir}", "/home/ralfkuns/mnt/daten")
    settings.sync()

if __name__ == "__main__":
    main()