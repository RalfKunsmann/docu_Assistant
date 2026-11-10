# search_profile.py

import os
import json
from pathlib import Path
from typing import Literal
from dataclasses import dataclass, asdict
from general import application, organisation
from PySide6.QtCore import QCoreApplication

SearchProfileLogic = Literal["AND", "OR"]

if os.name == "nt":
    profiles_path: str = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), organisation, application)
else:
    profiles_path: str = os.path.expanduser(os.path.join('~', '.config', organisation, application))

@dataclass
class SearchProfile:
    profile_name: str
    fts_match: str              # 1. Match-Bedingung
    path_where: str             # 2. WHERE-Bedingung Pfad/Name
    logic: SearchProfileLogic   # 3. "AND" oder "OR"

def get_profiles_path() -> Path:
    p = Path(profiles_path)
    p.mkdir(parents=True, exist_ok=True)
    return p / "profiles.json"

def load_profiles() -> list[SearchProfile]:
    path = get_profiles_path()
    if not path.exists():
        return []  # später mit Defaults füllen
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    profiles: list[SearchProfile] = []
    for item in data.get("profiles", []):
        profiles.append(SearchProfile(
            profile_name=item["profile_name"],
            fts_match=item.get("fts_match", ""),
            path_where=item.get("path_where", ""),
            logic=item.get("logic", "AND"),
        ))
    return profiles

def save_profiles(profiles: list[SearchProfile]) -> None:
    path = get_profiles_path()
    data = { # type: ignore
        "version": 1,
        "profiles": [asdict(p) for p in profiles],
    }
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def create_default_profiles() -> list[SearchProfile]:
    return [
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Inhalt: Zeichenkette 'rechnung' kommt irgendwo vor; kann also auch 'abrechnung' sein"),
            fts_match=QCoreApplication.translate("SearchProfile", "rechnung"),
            path_where="",
            logic="AND",
        ),
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Dateiname bzw. -pfad (die Zeichenkette 'verträge' kommt irgendwo vor)"),
            fts_match="",
            path_where=QCoreApplication.translate("SearchProfile", "verträge"),
            logic="AND",
        ),
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Inhalt kombiniert mit Dateiname oder Dateipfad"),
            fts_match=QCoreApplication.translate("SearchProfile", "rechnung UND 2024"),
            path_where=QCoreApplication.translate("SearchProfile", "Rechnung"),
            logic="OR",
        ),
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Inhalt: Zeichenketten 'rechnung' und '2024' im Abstand von max. 20 Zeichen"),
            fts_match=QCoreApplication.translate("SearchProfile", "nahe: rechnung 2024, 20"),
            path_where="",
            logic="AND",
        ),
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Inhalt: Zeichenketten 'rechnung' und '2024' im Abstand von max. 10 Zeichen"),
            fts_match=QCoreApplication.translate("SearchProfile", "nahe: rechnung 2024"),
            path_where="",
            logic="AND",
        ),
        SearchProfile(
            profile_name=QCoreApplication.translate("SearchProfile", "Inhalt kombininiert mit Verzeichnisausschluß: Zeichenkette 'rechnung' aber nicht 'privat' oder 'kfz'"),
            fts_match=QCoreApplication.translate("SearchProfile", "Rechnung"),
            path_where=QCoreApplication.translate("SearchProfile", "nicht privat und nicht kfz"),
            logic="AND",
        ),
    ]

def ensure_profiles_exist() -> list[SearchProfile]:
    profiles = load_profiles()
    if not profiles:
        profiles = create_default_profiles()
        save_profiles(profiles)
    return profiles
