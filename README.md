# Docu-Assistant

Lokales Programm zur schnellen Suche in Ordnern, Dateinamen und Dateiinhalten.

Der Docu-Assistant erstellt einen Suchindex für ein ausgewähltes Verzeichnis. Anschließend können Dokumente und Dateien gezielt durchsucht werden, ohne Ordnerstrukturen manuell durchsuchen zu müssen.

> Der Docu-Assistant arbeitet ausschließlich lesend. Dateien und Ordner werden nicht verändert.

## Einsatzbereiche

- Projektdokumentationen
- Technische Notizen
- Wissenssammlungen
- Textarchive
- Quelltextbestände
- E-Mail-Archive

## Unterstützte Dateiformate

| Format | Beschreibung |
|---|---|
| TXT | Textdateien |
| MD | Markdown-Dateien |
| PDF | PDF-Dokumente |
| ODT | LibreOffice-Writer-Dokumente |
| ODS | LibreOffice-Calc-Dateien |
| DOCX | Office-Textdokumente |
| XLSX | Office-Tabellen |
| EML | E-Mail-Dateien |

## Schnellstart

1. Programm starten.
2. Das zu durchsuchende Verzeichnis auswählen.
3. Einen Speicherort für die indexierten Dateiinhalte festlegen.
4. Die Indexierung durchführen.
5. Suchbegriffe eingeben.
6. Suche mit `F3` starten.
7. Trefferliste prüfen und gewünschte Datei öffnen.

## Indexierung

Vor der ersten Suche muss ein Verzeichnis indexiert werden. Dabei werden:

- Ordnerstrukturen erfasst
- Dateien registriert
- Dateiinhalte ausgelesen
- Suchdaten aufgebaut

Beim ersten Programmstart öffnet sich automatisch der Einstellungsdialog. Dort werden das zu indexierende Verzeichnis sowie der Speicherort für die indexierten Dateiinhalte festgelegt.

### Index aktualisieren

Aktualisieren Sie den Index, wenn Dateien hinzugefügt, geändert oder gelöscht wurden.

| Aktion | Aufruf |
|---|---|
| Index aktualisieren | Menü: `Suchen → Index aktualisieren` |
| Index aktualisieren | `F5` |

Für eine schnelle Suche sollte der Index auf einem schnellen lokalen Datenträger gespeichert werden.

## Suche

Es stehen zwei Suchfelder zur Verfügung:

- **Dateiinhalt:** Sucht nach Begriffen innerhalb von Dateien, z. B. Projektnamen, Vertragsnummern oder Fehlercodes.
- **Verzeichnis/Dateiname:** Sucht nach Begriffen in Ordner- und Dateinamen, z. B. `Rechnung`, `Protokoll` oder `2025`.

Beide Sucharten lassen sich kombinieren.

| Suchziel | Vorgehen |
|---|---|
| Nur Dateiinhalt durchsuchen | Feld für Dateiinhalt ausfüllen |
| Nur Datei- oder Ordnernamen durchsuchen | Feld für Verzeichnis/Dateiname ausfüllen |
| Kriterien kombinieren | Beide Felder ausfüllen und Verknüpfung wählen |

### Suchprofile

Wiederkehrende Suchabfragen können als Suchprofile gespeichert und später erneut geladen werden.

## Trefferliste

Suchergebnisse erscheinen im unteren Bereich des Programmfensters und werden, wenn möglich, nach Relevanz sortiert.

- Navigation: Pfeiltasten oder Bild auf/Bild ab
- Datei öffnen: Doppelklick, `Eingabetaste`, `Strg+O` oder Menü `Datei → Datei öffnen`
- Die Sortierung kann nach Spalten sowie auf- oder absteigend geändert werden.

## Tastenkürzel

| Tastenkombination | Funktion |
|---|---|
| `F2` | Einstellungsdialog öffnen |
| `F3` | Suche starten |
| `F5` | Index aktualisieren |
| `Strg+O` | Ausgewählte Datei öffnen |
| `Strg+S` | Aktuelles Suchprofil speichern |
| `Strg+U` | Suchprofil unter neuem Namen speichern |
| `Strg+Q` | Programm beenden |
| `Alt+P` | Profilauswahl aktivieren |
| `Alt+A` | Feld für Dateiinhalt aktivieren |
| `Alt+V` | Feld für Verzeichnis/Dateiname aktivieren |
| `Alt+K` | Feld für die Kriterienkombination aktivieren |
| `Alt+C` | Trefferliste aktivieren |
| `Eingabetaste` | Ausgewählte Datei öffnen |
| `Pfeil hoch` / `Pfeil runter` | Zeilenweise navigieren |
| `Bild auf` / `Bild ab` | Seitenweise navigieren |
| `Strg+Umschalt+C` | Pfad der ausgewählten Datei kopieren |

## Tipps für gute Suchergebnisse

- Möglichst eindeutige Suchbegriffe verwenden.
- Dateiinhalt und Dateiname bei Bedarf kombinieren.
- Den Index regelmäßig aktualisieren.
- Häufig verwendete Suchanfragen als Profil speichern.
- Den Index auf einem schnellen lokalen Laufwerk ablegen.
