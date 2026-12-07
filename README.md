# Feelings Flashcards
Erstelle Gefühlskarten mit illustrierten Bildern: aus Fotos von 1 bis 8 Personen entsteht ein
druckfertiges PDF mit 32 Gefühlskarten (80 × 120 mm, 4 je A4-Bogen, beidseitig).

## Datenschutz und Einwilligung
- Die Fotos werden zur Bilderzeugung an **Google Vertex AI** gesendet, die Angaben zu Alter und
  Geschlecht für die Rückseitentexte ebenfalls. Die Region steht in `VERTEX_AI_LOCATION`
  (Standard `global`); die Verarbeitung kann damit auch außerhalb der EU stattfinden.
- Verwende nur Fotos von Personen, die **eingewilligt** haben. Bei Kindern müssen die
  **Erziehungsberechtigten** zustimmen.
- Personen haben keinen Namen; sie heißen „Person 1“, „Person 2“ …
- Die Gesichtserkennung zum Zuschneiden läuft lokal (OpenCV).
- `--fotos-loeschen` entfernt nach dem Lauf die Zuschnitte im Laufordner; deine Originalfotos
  rührt das Programm nie an. Referenzfiguren bleiben für Nachbesserungen erhalten.
- `flashcards purge <lauf-id>` löscht einen kompletten Lauf.

## Installation
```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
copy .env.example .env          # dann Projekt-ID und Modelle eintragen
gcloud auth application-default login
flashcards check-vertex
```

## Einen Kartensatz erzeugen
1. Lauf beschreiben, siehe [examples/lauf.yaml](examples/lauf.yaml) (Fotos, Alter, Geschlecht,
   Stil, optional Hobbys, Umfeld und Umzuweisungen).
2. `flashcards create examples/lauf.yaml`
3. Je Person wird die Referenzfigur gezeigt: freigeben, neu erzeugen oder abbrechen
   (`--yes` gibt ohne Rückfrage frei).
4. Ergebnis: `output/<lauf-id>/gefuehlskarten.pdf` und Einzel-PNGs unter `karten/`.
   Beidseitig, Spiegelung an der langen Kante, 100 % drucken.

Wichtige Optionen:
- `--regenerate <gefühl-id>` erzeugt nur diese Karte neu und setzt das PDF neu zusammen.
- `--pause 60` feste Pause zwischen zwei Bildanfragen (Sekunden), `--parallel 1` gleichzeitige
  Anfragen.
- `--weiter-bei-fehler`: Standard ist, nach einem blockierten oder fehlgeschlagenen Bild keine
  weiteren Anfragen zu senden. Mit diesem Schalter laufen die übrigen Karten weiter.

Ein erneuter Aufruf mit gleichen Angaben ruft keinen Dienst auf; alles liegt im Laufordner
(`manifest.json`). Fehlgeschlagene Prompts werden nie automatisch wiederholt; ein blockiertes
Bild wird erst mit `--regenerate` erneut angefragt.

## Weitere Befehle
- `flashcards check-config` prüft die Konfiguration unter `config/`.
- `flashcards calibrate` Kalibrierseite für den Drucker-Versatz.
- `flashcards testbogen` 16 Seiten mit Platzhalterkarten für den Testdruck.
