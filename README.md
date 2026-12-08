# SV App – Gutachter-LaTeX-System

Weboberfläche zum Erstellen von Gutachten, Terminsberichten und Stellungnahmen als LaTeX-Dokument.

## Konzept

- **Projekte** (SQLite-Datenbank `data/svapp.db`): Jedes Projekt hat eine eindeutige
  **Gutachtensnummer** plus Stammdaten – Auftraggeber, Auftragnehmer, Einsatzort, Dokumentenart.
- **Dokumente**: Pro Projekt lassen sich Dokumente der Art Gutachten / Terminsbericht /
  Stellungnahme anlegen. Beim Erstellen werden die Platzhalter automatisch aus den
  Projektdaten **vorausgefüllt**.
- **Struktur per Drag & Drop**: Textbausteine (Abschnitte, Text, Roh-LaTeX) aus der
  Palette in die Dokumentstruktur ziehen, umordnen und in Abschnitten verschachteln.
- **Platzhalter** `{{name}}` und **Verweise** `[[abb:ID]]` (Abbildung) / `[[anh:N]]` (Anhang).
- **Textbaustein-Bibliothek**: Vorformulierte Bausteine (z. B. Haftungsausschluss) zentral
  pflegen und per Button ins Dokument übernehmen.
- **Anhang / Bilder**: Bilder hochladen, Anhang-Nr. und Bildunterschrift vergeben. Das
  LaTeX-Dokument enthält immer ein **Inhaltsverzeichnis** und einen **Anhangsbereich**
  (Anhang 1, 2, … mit Abbildungen). Verweise werden per `\label`/`\ref` gesetzt –
  Nummerierungen passen sich beim Umordnen automatisch an.
- **LaTeX-Vorschau**: Generiertes `.tex` ansehen/herunterladen; PDF-Kompilierung, sofern
  `pdflatex`/`xelatex` auf dem Server installiert ist.

## Start

Alles in einem (holt das Repo, startet den Server, öffnet den Browser):

```bash
./start.sh
```

Schnellstart ohne Download (Repo liegt bereits lokal, z. B. zum Ausprobieren):

```bash
./start-lokal.sh
```

oder manuell:

```bash
python3 server.py
```

Dann im Browser öffnen: http://127.0.0.1:8000

Nur Python-Standardbibliothek nötig – keine Installation von Paketen erforderlich.
Optional: `pdflatex` oder `xelatex` installieren, um direkt PDFs kompilieren zu können.

Umgebungsvariablen: `SV_APP_DIR` (Zielverzeichnis), `SV_APP_BRANCH` (Branch), `SV_APP_PORT` (Port).

## Aufbau

- `server.py` – HTTP-Server (nur Loopback, 127.0.0.1:8000) mit JSON-API und LaTeX-Rendering
- `static/` – Weboberfläche (vanilla HTML/CSS/JS, Drag & Drop per HTML5-DnD)
- `data/report.json` – gespeicherte Struktur und Platzhalter-Werte (wird beim ersten Start angelegt)

## API

| Methode | Pfad | Beschreibung |
| --- | --- | --- |
| GET/POST | `/api/projects`, PUT/DELETE `/api/projects/<id>` | Projekte verwalten |
| GET/POST | `/api/documents?project_id=`, `/api/document/<id>` | Dokumente (anlegen vorbefüllt) |
| PUT | `/api/document/<id>` | Struktur speichern |
| PUT | `/api/document/<id>/values` | Platzhalter-Werte speichern |
| POST/GET/PUT/DELETE | `/api/document/<id>/images...` | Bilder hochladen/verwalten |
| GET | `/api/document/<id>/latex`, `/tex/download`, POST `.../compile` | LaTeX / PDF |
| GET/POST/PUT/DELETE | `/api/bausteine...` | Textbaustein-Bibliothek |
| POST | `/api/reset` | Datenbank zurücksetzen |
