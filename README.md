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
- „Fotos löschen“ (Weboberfläche) bzw. `--fotos-loeschen` (CLI) entfernt die Fotos und
  Zuschnitte im Laufordner; Fotos außerhalb davon (deine Originale) rührt das Programm nie an.
  Referenzfiguren bleiben für Nachbesserungen erhalten.
- „Kartensatz löschen“ (Weboberfläche) bzw. `flashcards purge <lauf-id>` löscht einen
  kompletten Lauf.
- Die Weboberfläche lauscht nur auf `127.0.0.1`; andere Rechner im Netzwerk erreichen sie nicht.

## Start in drei Schritten
1. **Installieren** (einmalig, Python ab 3.12):
   ```
   python -m venv .venv
   .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
   pip install -e .
   ```
2. **Vertex AI einrichten**: `.env` ausfüllen und bei Google anmelden, siehe
   [Google Vertex AI einrichten](#google-vertex-ai-einrichten).
3. **`flashcards web`** starten (oder kurz `make dev`). Die Oberfläche öffnet sich im Browser
   unter http://localhost:8501 und ist nur auf diesem Rechner erreichbar.

Kurzbefehle mit `make` (GNU make): `make dev` startet die Oberfläche, `make probe` den
Probemodus, `make install` richtet `.venv` ein, `make test`, `make lint` und `make check` prüfen
den Code. `make` allein zeigt alle Ziele.

In der Oberfläche: Personen mit Foto, Alter, Geschlecht und optional Hobbys und Umfeld anlegen,
Stil wählen, Einwilligung bestätigen → Referenzfiguren freigeben → Karten ansehen, einzeln
nachbessern (Bild oder Text neu, Text bearbeiten, anderer Person zuweisen) → PDF herunterladen.

`flashcards web --probe` startet einen Probemodus mit Platzhalterbildern, der nichts an Google
sendet (zum Ausprobieren der Oberfläche). Für Entwicklung: `pip install -e .[dev]`, Prüfung des
Zugangs mit `flashcards check-vertex`.

## Google Vertex AI einrichten
Einmalig, mit einem Google-Konto, das ein Cloud-Projekt mit Abrechnung hat:
1. In der Google Cloud Console ein Projekt anlegen oder wählen und die **Vertex AI API**
   aktivieren.
2. [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) installieren und anmelden:
   `gcloud auth application-default login`. Die Anmeldung gilt für dieses Benutzerkonto auf
   diesem Rechner; einen Schlüssel braucht es dafür nicht.
3. `.env.example` nach `.env` kopieren und ausfüllen:
   - `VERTEX_AI_PROJECT_ID`: ID des Projekts (nicht der Anzeigename)
   - `VERTEX_AI_LOCATION`: `global` (Standard)
   - `VERTEX_AI_IMAGE_MODEL`: Bildmodell, `gemini-nano-banana-2.1`
   - `VERTEX_AI_TEXT_MODEL`: Textmodell für die Rückseiten, ein Gemini-Modell. Alternativ ein
     Claude-Modell: dieses vorher im **Model Garden** von Vertex AI aktivieren (Modellkarte
     öffnen, „Aktivieren“, Nutzungsbedingungen bestätigen); Modellnamen mit „claude“ nutzen
     automatisch den Anthropic-Client.
   - Nur mit Service-Account statt persönlicher Anmeldung: `GOOGLE_APPLICATION_CREDENTIALS`
     auf die JSON-Schlüsseldatei setzen (liegt außerhalb des Repos oder in `secrets/`).
   - **OpenAI statt Nano Banana (optional):** `VERTEX_AI_IMAGE_MODEL` auf ein OpenAI-Bildmodell
     setzen, z. B. `gpt-image-2.6-flare` (Namen mit „gpt-image“ oder „dall-e“ gehen an
     OpenAI), `OPENAI_API_KEY` eintragen und `pip install -e .[openai]` ausführen. Die Texte
     kommen weiter von Vertex AI. Fotos und Referenzfiguren gehen dann an OpenAI.
4. `flashcards check-vertex` sendet ein Testbild ohne Personenbezug und eine kurze Textanfrage
   und meldet je Modell „OK“ oder den Fehler mit Hinweis, was fehlt.

`.env` und Schlüsseldateien nie committen. Jede Bildanfrage kostet Geld und Kontingent; ein
Kartensatz braucht je Person eine Referenzfigur plus 32 Bilder.

## Einen Kartensatz über die Kommandozeile erzeugen
1. Lauf beschreiben, siehe [examples/lauf.yaml](examples/lauf.yaml) (je Person Foto, Alter,
   Geschlecht und optional Hobbys und Umfeld; dazu Stil und optional Umzuweisungen).
2. `flashcards create examples/lauf.yaml`
3. Je Person wird die Referenzfigur gezeigt: freigeben, neu erzeugen oder abbrechen
   (`--yes` gibt ohne Rückfrage frei).
4. Ergebnis: `output/<lauf-id>/gefuehlskarten.pdf` und Einzel-PNGs unter `karten/`.
   Beidseitig, Spiegelung an der langen Kante, 100 % drucken.

Wichtige Optionen:
- `--regenerate <gefühl-id>` erzeugt nur diese Karte neu und setzt das PDF neu zusammen.
- `--pause 60` feste Pause zwischen zwei Bildanfragen (Sekunden), `--parallel 1` gleichzeitige
  Anfragen.
- `--weiter-bei-fehler`: Standard ist, nach einem fehlgeschlagenen Bild (Fehler, nicht Blockade)
  keine weiteren Anfragen zu senden. Mit diesem Schalter laufen die übrigen Karten weiter.

Blockiert Google ein Bild, laufen die übrigen Karten weiter. Sind alle Karten einmal versucht,
fragt der Lauf die blockierten automatisch mit einer anders formulierten Prompt-Fassung an und
die dann noch blockierten mit einer zweiten. Was nach diesen drei verschiedenen Prompts fehlt,
wird am Ende gelistet. Derselbe Prompt wird nie erneut gesendet.

Ein erneuter Aufruf mit gleichen Angaben ruft keinen Dienst auf; alles liegt im Laufordner
(`manifest.json`). Ein fehlgeschlagenes Bild wird erst mit `--regenerate` erneut angefragt.

## Drucken
Ausführlich in [docs/druckanleitung.md](docs/druckanleitung.md). Kurz:
- A4, beidseitig, **Spiegelung an der langen Kante**, Skalierung **100 %** („Tatsächliche
  Größe“, nicht „An Seite anpassen“); Papier ab 160 g/m².
- Einmal je Drucker kalibrieren: `flashcards calibrate` drucken, Versatz der Rückseite messen
  und in `config/print.yaml` (`versatz_x_mm`, `versatz_y_mm`) eintragen. Die Korrektur wirkt
  nur auf die Rückseiten und gilt für alle danach erzeugten PDFs.
- Vor dem ersten echten Satz `flashcards testbogen` drucken und prüfen, dass Vorder- und
  Rückseite übereinanderliegen.
- Nach dem Druck entlang der Schnittmarken schneiden (6 gerade Schnitte je Bogen); jede Karte
  misst 80 × 120 mm.

## Anpassen
Gefühle, Bildstile und Altersstufen stehen als YAML-Dateien unter `config/`. Wie man sie ändert
oder ergänzt und was eine Änderung bei bestehenden Läufen auslöst:
[docs/anpassen.md](docs/anpassen.md).

## Weitere Befehle
- `flashcards check-config` prüft die Konfiguration unter `config/`.
- `flashcards calibrate` Kalibrierseite für den Drucker-Versatz.
- `flashcards testbogen` 16 Seiten mit Platzhalterkarten für den Testdruck.
