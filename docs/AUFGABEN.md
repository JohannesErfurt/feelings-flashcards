# Aufgaben: Feelings Flashcards

Abgeleitet aus [PROJEKTPLAN.md](PROJEKTPLAN.md). Stand: 06.12.2026

**Konventionen**
- ID `T<Meilenstein>.<Nr>`; „Abhängig von“ nennt Aufgaben, die vorher fertig sein müssen.
- Eine Aufgabe ist erledigt, wenn alle Akzeptanzkriterien erfüllt sind, `pytest` und `ruff` grün sind und der Code auf `main` liegt.
- Maße: 300 dpi; Karte 80 × 120 mm = 945 × 1417 px; mit 2 mm Beschnitt je Seite 84 × 124 mm = 992 × 1465 px; Bildbereich 80 × 95 mm = 945 × 1122 px.
- Ein Kartensatz hat immer 32 Karten = 8 A4-Bögen = 16 PDF-Seiten.

**Offene Fragen:** keine. Alle Entscheidungen stehen in Plan Abschnitt 10 (u. a. kein Name, höchstens 8 Personen, Web-UI nur auf `localhost`).

---

## M0 – Grundgerüst

### T0.1 Projektgerüst anlegen
Abhängig von: –
- [x] `pyproject.toml` mit Paket `feelings_flashcards` im `src/`-Layout, Python ≥ 3.12, Extras `dev` (pytest, ruff).
- [x] `pip install -e ".[dev]"` läuft auf einer frischen virtuellen Umgebung unter Windows ohne Fehler.
- [x] `flashcards --help` gibt die Hilfe der CLI (typer) aus.
- [x] `pytest` läuft mit mindestens einem Test grün; `ruff check` ohne Befund.
- [x] `.gitignore` enthält `output/`, `.env`, `secrets/`, virtuelle Umgebungen.
- [x] `.env.example` enthält `VERTEX_AI_PROJECT_ID`, `VERTEX_AI_LOCATION=global`, `VERTEX_AI_IMAGE_MODEL`, `VERTEX_AI_TEXT_MODEL`.

### T0.2 Konfigurationsmodelle und Loader
Abhängig von: T0.1
- [x] Pydantic-Modelle für `Person`, `Altersstufe`, `Emotion`, `EmotionSet`, `Style`, `Run`, `PrintSettings`.
- [x] `Person` hat Pflichtfelder `foto`, `alter` (ganze Zahl ≥ 2), `geschlecht` (`maennlich` / `weiblich` / `divers`); es gibt kein Namensfeld. Personen werden über eine laufende Nummer (Person 1 … 8) identifiziert.
- [x] `Run` enthält 1 bis 8 Personen, einen Stil, ein Gefühls-Set und optionale Angaben (Hobbys, Umfeld; seit 23.12.2026 je Person).
- [x] `EmotionSet` muss genau 32 Gefühle mit eindeutigen IDs enthalten, sonst Fehler.
- [x] Ungültige Datei führt zu einer Fehlermeldung mit Dateiname und fehlerhaftem Feld, nicht zu einem Stacktrace.
- [x] Tests decken je ein gültiges und mindestens vier ungültige Beispiele ab (Alter 1, unbekanntes Geschlecht, 31 Gefühle, 9 Personen).

### T0.3 Gefühls-Set mit 32 Gefühlen
Abhängig von: T0.2
- [x] `config/emotions/standard_32.yaml` mit den 32 Gefühlen aus Plan Abschnitt 4.1, in der Reihenfolge der Tabelle zeilenweise gelesen (fröhlich, schüchtern, müde, enttäuscht, traurig, …), damit die reihum-Verteilung jeder Person Gefühle aus allen vier Gruppen gibt.
- [x] Jedes Gefühl hat `id`, `adjektiv`, `pose` (englisch, für den Bild-Prompt), `beschreibung_standard` für alle vier Altersstufen und `beispiel_hinweis`.
- [x] `pose` beschreibt Mimik **und** Körperhaltung/Gestik; leicht verwechselbare Gruppen (wütend/frustriert/genervt, schüchtern/verlegen, traurig/enttäuscht) unterscheiden sich in mindestens einem körpersprachlichen Merkmal.
- [x] Standardtexte halten die Längenregeln ihrer Altersstufe aus T0.6 ein (automatischer Test).
- [x] Datei lädt ohne Fehler (Test).

### T0.4 Stile anlegen
Abhängig von: T0.2
- [x] Vier Stile: `aquarell`, `vektor`, `comic`, `3d`.
- [x] Jeder Stil hat Name, Prompt-Baustein, Negativ-Hinweise und Hintergrundvorgabe (einfarbig hell).
- [x] Alle Stile laden ohne Fehler (Test).

### T0.5 Vertex-AI-Zugang prüfen
Abhängig von: T0.1, `VERTEX_AI_PROJECT_ID` in `.env` eingetragen
- [x] `settings.py` liest `VERTEX_AI_PROJECT_ID`, `VERTEX_AI_LOCATION`, `VERTEX_AI_IMAGE_MODEL`, `VERTEX_AI_TEXT_MODEL` aus `.env` bzw. Umgebungsvariablen.
- [x] `flashcards check-vertex` erzeugt ein Testbild ohne Personenbezug (`output/check/`) und eine kurze Testantwort des Textmodells über Vertex (Claude über `AnthropicVertex`, jedes andere Modell, z. B. Gemini, über `google-genai`). Geprüft am 06.12.2026 mit Gemini-Bild- und -Textmodell.
- [x] Fehlt eine Variable oder die Anmeldung, nennt die Meldung, was fehlt und wie man es behebt (z. B. `gcloud auth application-default login`).
- [x] Ist Claude im Projekt nicht aktiviert, sagt die Meldung das ausdrücklich (Hinweis auf den Model Garden). (nur relevant, wenn ein Claude-Modell gewählt ist; Meldung per Unit-Test belegt)
- [x] Keine Zugangsdaten im Repository (`git grep` auf Schlüsselmuster ohne Treffer).

### T0.6 Altersstufen
Abhängig von: T0.2
- [x] `config/altersstufen.yaml` mit `kita` (2–5), `grundschule` (6–10), `jugendliche` (11–15), `erwachsene` (ab 16) und je Stufe: Höchstzahl Sätze, Höchstzahl Wörter pro Satz, Erzählperspektive, Schriftgröße Rückseite, Stilhinweise für den Text-Prompt.
- [x] `altersstufe_fuer(alter)` liefert die richtige Stufe; Tests für die Grenzen 2, 5, 6, 10, 11, 15, 16 und 80.
- [x] Alter unter 2 wird mit verständlicher Meldung abgelehnt.

---

## M1 – Bild-Machbarkeit auf Vertex

### T1.1 Schnittstelle `ImageProvider` und Gemini-Implementierung
Abhängig von: T0.5
- [x] `ImageProvider.generate(prompt, reference_images, aspect_ratio, seed=None) -> bytes` als abstrakte Schnittstelle.
- [x] `VertexGeminiProvider` nutzt `google-genai` mit `vertexai=True`, Projekt und Region aus den Einstellungen, und übergibt Referenzbilder.
- [x] Bei Fehlern 429/5xx bis zu 3 Wiederholungen mit wachsender Wartezeit.
- [x] Blockiert der Sicherheitsfilter, wird `ImageBlockedError` mit Begründung des Dienstes ausgelöst.
- [x] Jeder Aufruf protokolliert Modell, Dauer und Ergebnis (ok/blockiert/Fehler).
- [x] Unit-Tests mit gemocktem Client für Erfolg, Wiederholung und Blockade.

### T1.2 Imagen-Implementierung
Abhängig von: T1.1
- [x] `VertexImagenProvider` erfüllt dieselbe Schnittstelle (Subject Customization mit Referenzbild).
- [x] `person_generation` ist konfigurierbar; der gesetzte Wert wird protokolliert.
- [x] Gleiche Fehlerbehandlung und Tests wie T1.1.

### T1.3 Prompt-Bausteine für Referenzfigur und Gefühle
Abhängig von: T0.4, T0.6
- [x] `build_reference_prompt(style, person)` erzeugt einen Prompt für eine Ganzkörperfigur mit neutralem Ausdruck auf einfarbigem Hintergrund; Alter und Geschlecht der Person fließen ein.
- [x] `build_emotion_prompt(style, person, emotion)` verlangt ausdrücklich: gleiche Figur, gleiche Kleidung, gleicher Stil wie die Referenz; Gefühl über Mimik und Körperhaltung; kein Text im Bild.
- [x] Snapshot-Tests für je einen Stil, eine Person und ein Gefühl.

### T1.4 Spike-Skript ausführen
Abhängig von: T1.1, T1.2, T1.3
- [x] Skript erzeugt für je 1 Foto pro Altersstufe (4 Fotos) × 2 Stile × 2 Modelle je eine Referenzfigur und 3 Gefühle (fröhlich, traurig, wütend) = 64 Bilder.
- [x] Zusätzlich ein Lauf mit 2 Personen im selben Stil, um zu prüfen, ob die Figuren zusammenpassen.
- [x] Ergebnisse liegen in `output/spike/<modell>/<foto>/<stil>/`, dazu je Kombination eine Übersicht (alle Bilder nebeneinander).
- [x] Blockierte Anfragen werden mit Begründung in einer Ergebnistabelle (CSV) aufgeführt statt das Skript abzubrechen.
- [x] Dauer und, soweit ermittelbar, Kosten pro Bild sind in der CSV erfasst.

### T1.5 Modellentscheidung dokumentieren
Abhängig von: T1.4
- [x] `docs/entscheidungen/001-bildmodell.md` bewertet das gewählte Modell je 1–5 in (Imagen entfällt laut Entscheidung vom 06.12.2026): Ähnlichkeit zur Person, Konsistenz zwischen Karten, Stiltreue, Erkennbarkeit des Gefühls, Zusammenpassen mehrerer Personen, Kosten, Verhalten bei Kinderfotos (je Altersstufe).
- [x] Falls Kinder blockiert werden, enthält das Dokument den nächsten Schritt (Nur ein Modell geprüft; Blockaden im 3D-Stil sind dokumentiert, nächster Schritt steht im Dokument) (z. B. Freischaltung bei Google beantragen) und M4 wird nicht begonnen.
- [x] Das gewählte Modell ist in `.env.example` und `.env` als `VERTEX_AI_IMAGE_MODEL` eingetragen.

---

## M2 – Druck-Layout (parallel zu M1)

### T2.1 Vorderseite rendern
Abhängig von: T0.2
- [x] `render_front(image, emotion, settings) -> PNG` erzeugt 992 × 1465 px (inkl. Beschnitt) bei 300 dpi.
- [x] Bild füllt den Bildbereich 80 × 95 mm, wird mittig zugeschnitten und nicht verzerrt.
- [x] Adjektiv steht zentriert unter dem Bild; das längste Adjektiv des Sets passt in einer Zeile ohne Abschneiden (Test über alle 32).
- [x] Wichtige Inhalte halten mindestens 3 mm Abstand zur Schnittkante.
- [x] Schrift ist eingebettet (aus `assets/fonts/`), keine Systemschrift. (Atkinson Hyperlegible, SIL OFL, mit `OFL.txt`)

### T2.2 Rückseite rendern
Abhängig von: T0.2, T0.6
- [x] `render_back(emotion, texts, altersstufe, settings) -> PNG` in gleicher Größe wie die Vorderseite.
- [x] Enthält Adjektiv als Überschrift, Beschreibung und Beispielsatz; Grundschriftgröße kommt aus der Altersstufe.
- [x] Text wird umbrochen; ist er zu lang, wird die Schrift bis zu einer Mindestgröße (10 pt, Kita/Grundschule 14 pt) verkleinert; passt er dann nicht, wird `TextTooLongError` ausgelöst.
- [x] `fits(texts, altersstufe) -> bool` ist separat aufrufbar (für T3.2).
- [x] Tests für kurzen Text, langen Text mit Verkleinerung und zu langen Text.

### T2.3 A4-Bögen als PDF setzen
Abhängig von: T2.1, T2.2
- [x] PDF im Format A4 hoch; je Bogen 2 × 2 Karten à 80 × 120 mm, zentriert, ohne Abstand zwischen den Karten.
- [x] 32 Karten ergeben genau 16 Seiten in der Reihenfolge Vorderseite 1, Rückseite 1, … Vorderseite 8, Rückseite 8.
- [x] Modus „lange Kante“: Karte vorne in Spalte *s*, Zeile *z* liegt hinten in Spalte *1 − s*, Zeile *z*. Modus „kurze Kante“: Spalte *s*, Zeile *1 − z*.
- [x] Schnittmarken liegen nur außerhalb des Kartenbereichs und sind abschaltbar.
- [x] Unit-Tests prüfen Seitenzahl, die Positionen beider Modi und die Kartengröße im PDF (Toleranz 0,1 mm).

### T2.4 Kalibrierseite und Versatzkorrektur
Abhängig von: T2.3
- [x] `flashcards calibrate` erzeugt ein zweiseitiges PDF mit Fadenkreuzen und mm-Skala vorne und hinten.
- [x] `print.yaml` nimmt Versatz x/y in mm auf; er wird nur auf Rückseiten angewendet.
- [x] Test prüft, dass ein Versatz von (1,0; −0,5) mm die Rückseiten-Positionen genau so verschiebt.

### T2.5 Testdruck
Abhängig von: T2.4
- [x] Testbogen mit Platzhalterkarten doppelseitig gedruckt (lange Kante, 100 % Skalierung).
- [x] Gemessen: Karten 80 × 120 mm (± 0,5 mm); Rückseiten sitzen hinter den richtigen Vorderseiten; Versatz nach Korrektur < 1,5 mm.
- [x] Druckereinstellungen und gemessener Versatz in `docs/druckanleitung.md` festgehalten.
  Stand 21.12.2026 (HP Smart Tank 7000, 80 g/m², vom PC mit „Tatsächliche Größe“): Karten etwa 80,4–80,5 × 120 mm, Korrektur x −0,25 mm, y +5 mm. Der y-Wert ist am farbigen Testbogen ermittelt; die Kalibrierseite zeigt diesen Versatz nicht. Kontrolldruck des Testbogens mit Korrektur passt.

---

## M3 – Rückseitentexte (parallel zu M1)

### T3.1 Text-Anbindung: Claude über Vertex AI
Abhängig von: T0.5
- [x] `TextProvider.generate(person, altersstufe, emotion, kontext) -> {beschreibung, beispiel}` über `AnthropicVertex` mit Projekt, Region und Modell aus den Einstellungen. (Gemini über google-genai, Claude über AnthropicVertex; Gemini ist das aktive Modell)
- [x] Antwort wird gegen ein Pydantic-Schema validiert; ungültige Antwort → direkt Fallback, ohne Wiederholung (Entscheidung vom 21.12.2026, wegen der Regel „keine automatischen Wiederholungen bei Google“; per `max_wiederholungen` weiterhin einstellbar).
- [x] Fallback bei jedem Fehler: `beschreibung_standard` der Altersstufe und ein allgemeines Beispiel aus `beispiel_hinweis`; der Lauf bricht nicht ab, der Fallback wird protokolliert.
- [x] Unit-Tests mit gemocktem Client für Erfolg, ungültiges JSON und Ausfall.

### T3.2 Prompts je Altersstufe
Abhängig von: T3.1, T0.6, T2.2
- [x] Prompt-Vorlage nutzt die Regeln der Altersstufe aus `altersstufen.yaml` (Satzanzahl, Wörter pro Satz, Perspektive, Stilhinweise).
- [x] Beschreibung und Beispiel sind für alle Altersstufen in der Ich-Form; wo die Grammatik ein Geschlecht verlangt, passt es zur Angabe, bei `divers` wird neutral formuliert.
- [x] Der Beispielsatz greift, wenn vorhanden, eine Angabe zu Hobbys oder Umfeld auf.
- [x] Neuer Aufbau (Entscheidung vom 21.12.2026): Die Rückseite beginnt mit einer festen Erklärung je Gefühl und Altersstufe (`beschreibung_standard`, Ich-Form): wie es sich anfühlt, wann ich es spüre, warum es wichtig ist, bei Erwachsenen zusätzlich, was hilft. Das Textmodell schreibt nur noch den persönlichen Satz „Wenn ich …“ für die Box „ZUM BEISPIEL“, ohne das Gefühlswort zu wiederholen (Länge: `beispiel_max_woerter` je Stufe). Hobbys höchstens eines und nur, wenn es passt; das Umfeld wird nicht ausdrücklich genannt.
- [x] Beispiele passen zur Lebenswelt der Stufe (Kita-Alltag, Schule, Freundeskreis/Online, Arbeit/Familie).
- [x] Texte werden mit `fits()` aus T2.2 geprüft; zu lange Texte werden direkt durch den Fallback ersetzt, ohne Kürzungsauftrag (Entscheidung vom 21.12.2026, keine zweite Anfrage an Google; per `kuerzen` weiterhin einstellbar).
- [x] Texte bewerten Gefühle nicht als „falsch“ oder „schlecht“.

### T3.3 Textprüfung durch Menschen
Abhängig von: T3.2, T0.3
- [x] Für je eine Beispielperson pro Altersstufe alle 32 Texte erzeugt und gelesen.
  21.12.2026 mit `gemini-3.8-flash`, je 32 Karten im Kartendesign gerendert (`output/t3_3/neuer_aufbau_*`): Kita (4 Jahre, männlich, Bauklötze/Sandkasten, Kita), Grundschule (8 Jahre, weiblich, Basteln/Rennen/Klettern, Schule), Jugendliche (13 Jahre, divers, Gaming/Zeichnen, ohne Umfeld), Erwachsene (38 Jahre, weiblich, Laufen/Kochen, Arbeit). Kein Fehler, kein Fallback, alle Texte passen auf die Karte.
- [x] Höchstens 3 Texte pro Altersstufe müssen nachgebessert werden; Befunde fließen in die Prompts ein.
  Vom Nutzer am 21.12.2026 geprüft: alle Texte aller vier Stufen in Ordnung. Befunde aus den Vorläufen sind eingeflossen (alter Aufbau: Hobby zu oft, „In der Schule …“ → neuer Aufbau; Grundschule: Gefühlswort wiederholt, doppeltes „wenn“ → Prompt nachgeschärft).

---

## M4 – Durchgängige Pipeline

### T4.1 Eingabefotos prüfen und aufbereiten
Abhängig von: T0.1
- [x] Akzeptiert JPG, PNG, HEIC; dreht nach EXIF-Ausrichtung.
- [x] ~~Bricht je Foto mit verständlicher Meldung ab, wenn kein oder mehr als ein Gesicht erkannt wird oder das Foto kleiner als 512 px an der kurzen Seite ist.~~ Geändert am 21.12.2026: Jedes lesbare Foto wird angenommen. Mit erkanntem Gesicht wird auf Kopf und Oberkörper zugeschnitten (bei mehreren das größte), sonst (z. B. geneigter Kopf) das ganze Foto verwendet. Abgelehnt werden nur fehlende, unlesbare oder nicht unterstützte Dateien.
- [x] Erzeugt einen Zuschnitt mit Kopf und Oberkörper, höchstens 2048 px Kantenlänge.
- [x] Tests mit Beispielbildern: 0, 1 und 2 Gesichter, gedrehtes Foto, zu kleines Foto.

### T4.2 Verteilung der Gefühle auf Personen
Abhängig von: T0.2
- [x] `assign(emotions, persons) -> {emotion_id: person_id}` verteilt reihum in Set-Reihenfolge.
- [x] Jede Person bekommt `32 // n` oder `32 // n + 1` Karten (Tests für 1 bis 8 Personen; 4 Personen → 8/8/8/8; 3 Personen → 11/11/10).
- [x] Gleiche Eingabe ergibt immer dieselbe Zuteilung.
- [x] Manuelle Umzuweisung einzelner Karten wird übernommen und im Manifest gespeichert.

### T4.3 Pipeline mit Zwischenständen und Caching
Abhängig von: T1.5, T2.3, T3.2, T4.1, T4.2
- [x] Jeder Lauf hat einen Ordner `output/<lauf-id>/` mit `manifest.json` (Personen, Zuteilung, Eingabe-Hashes, Modelle, Status je Karte).
- [x] Erneuter Aufruf mit gleichen Eingaben erzeugt keine neuen Bilder oder Texte (0 API-Aufrufe, per Test mit Mock nachgewiesen).
- [x] Änderung an Stil erzeugt alle Bilder neu; Änderung an der Referenz einer Person nur deren Karten; Änderung an Angaben einer Person nur deren Texte; Umzuweisung einer Karte nur diese Karte.
- [x] Fällt eine Karte aus (blockiert/Fehler), laufen die übrigen weiter (mit `--weiter-bei-fehler`; Standard ist nach Absprache Stopp ohne weitere Anfragen); am Ende werden die fehlenden Karten gelistet und kein unvollständiges PDF als fertig gemeldet. Geändert am 21.12.2026: Eine Blockade stoppt nie; nach dem ersten Durchgang werden blockierte Bilder automatisch mit zwei anderen Prompt-Fassungen versucht. `--weiter-bei-fehler` gilt nur noch für andere Fehler.
- [x] Bilder werden parallel erzeugt (konfigurierbare Anzahl gleichzeitiger Aufrufe).

### T4.4 Freigabe der Referenzfiguren
Abhängig von: T4.3
- [x] Nach Stufe 2 wird je Person die Referenzfigur angeboten: freigeben / neu erzeugen / abbrechen.
- [x] Karten einer Person werden erst nach Freigabe ihrer Referenz erzeugt.
- [x] CLI-Schalter `--yes` überspringt die Freigabe für automatische Läufe.
- [x] Freigegebene Referenzen werden im Manifest vermerkt und bei späteren Läufen wiederverwendet.

### T4.5 CLI-Befehl `flashcards create`
Abhängig von: T4.4
- [x] `flashcards create lauf.yaml` liest Personen (Foto, Alter, Geschlecht), Stil und optionale Angaben aus einer YAML-Datei; ein Beispiel liegt unter `examples/lauf.yaml`.
- [x] `--regenerate <gefühl-id>` erzeugt nur diese Karte neu und setzt das PDF neu zusammen.
- [x] Ergebnis: `output/<lauf-id>/gefuehlskarten.pdf` und Einzel-PNGs aller Vorder- und Rückseiten.
- [x] Die CLI zeigt den Fortschritt (Stufe, Karte x/32) und am Ende den Pfad zum PDF.

### T4.6 Datenschutz
Abhängig von: T4.3
- [x] Option „Fotos nach dem Lauf löschen“ (`--fotos-loeschen`) entfernt die Zuschnitte im Laufordner; Referenzfiguren bleiben für Nachbesserungen. Die Originalfotos des Nutzers werden nicht gelöscht (Entscheidung vom 07.12.2026).
- [x] `flashcards purge <lauf-id>` löscht einen kompletten Lauf.
- [x] Hinweis zur Einwilligung der Abgebildeten bzw. Eltern und zur Verarbeitung durch Google (Region `global`) steht in README und in der Hilfe.

### T4.7 End-to-End-Abnahme
Abhängig von: T4.5, T4.6, T0.3
- [x] Automatischer E2E-Test mit gemockten Diensten erzeugt aus 1 und aus 4 Testpersonen je ein PDF mit 16 Seiten.
- [ ] Echter Lauf mit 1 Kind (Grundschule) und echter Lauf mit 4 Personen verschiedener Altersstufen, jeweils ohne Eingriff außer der Referenzfreigabe.
- [ ] Gedruckter Satz: mindestens 80 % der 32 Gefühle sind für eine unbeteiligte Person allein an der Vorderseite richtig benennbar.

---

## M5 – Web-Oberfläche

### T5.1 Personen und Einstellungen erfassen
Abhängig von: T4.5
- [x] Personenliste, in der man 1 bis 8 Personen hinzufügen und entfernen kann; je Person Foto-Upload, Alter, Geschlecht. Personen erscheinen als „Person 1“, „Person 2“ … mit Vorschaubild.
- [x] Die abgeleitete Altersstufe wird neben dem Alter angezeigt.
- [x] Auswahl des Stils mit Beispielbild je Stil; optionale Felder für Hobbys und Umfeld (seit 23.12.2026 je Person).
  Beispielbilder für alle vier Stile in `assets/stile/` (KI-Figur, kein echtes Foto); „Comic“ am 21.12.2026 aus dem 3D-Beispiel als Referenz erzeugt.
- [x] Einwilligung („Die abgebildeten Personen bzw. Erziehungsberechtigten sind einverstanden“) muss bestätigt werden, bevor etwas an Vertex geht.
- [x] Prüffehler aus T4.1 erscheinen als Meldung an der betroffenen Person.
- [x] Vor dem Start wird angezeigt, wie viele Karten jede Person bekommt.

### T5.2 Referenzen freigeben
Abhängig von: T5.1
- [x] Alle Referenzfiguren werden nebeneinander angezeigt; je Figur „freigeben“ und „neu erzeugen“.
- [x] Erst wenn alle freigegeben sind, startet die Erzeugung der Karten; Fortschritt wird angezeigt (Karte x/32).

### T5.3 Vorschau und Nachbesserung
Abhängig von: T5.2
- [x] Alle 32 Karten (Vorder- und Rückseite) werden als Vorschau angezeigt, gruppiert oder filterbar nach Person.
- [x] Je Karte: Bild neu erzeugen, Text neu erzeugen, Text direkt bearbeiten, Karte einer anderen Person zuweisen.
- [x] Änderungen erzeugen nur die betroffene Karte neu (Caching aus T4.3).

### T5.4 Export
Abhängig von: T5.3
- [x] Download des druckfertigen PDFs und optional eines ZIP mit Einzel-PNGs.
- [x] Unter dem Download-Knopf steht die Druckanleitung (beidseitig, lange Kante, 100 %).
- [x] Download ist erst möglich, wenn alle 32 Karten vorhanden sind.

### T5.5 Lokaler Start
Abhängig von: T5.4
- [x] `flashcards web` startet die Oberfläche und öffnet sie im Browser.
  Stand: Befehl umgesetzt (Streamlit öffnet den Browser selbst); im Test lief die Oberfläche mit denselben Startparametern. Am 21.12.2026 auf dem Rechner des Nutzers erfolgreich gestartet.
- [x] Der Server lauscht nur auf `127.0.0.1` (`localhost`); von einem anderen Rechner im Netzwerk ist er nicht erreichbar (geprüft am 07.12.2026: lauscht nur auf 127.0.0.1, Verbindung über die Netzwerkadresse wird verweigert).
- [x] Fehlt `VERTEX_AI_PROJECT_ID` oder die Google-Anmeldung, zeigt die Oberfläche beim Start einen verständlichen Hinweis statt eines Fehlers.
- [x] README beschreibt den Start in drei Schritten (installieren, `.env` ausfüllen, `flashcards web`).

### ~~T5.6 Nutzertest~~ (gestrichen)
Entfällt (Entscheidung vom 21.12.2026): Es reicht, wenn der Nutzer selbst einen Kartensatz erstellen kann; ein Test mit einer nicht-technischen Person ist nicht nötig.
- [x] ~~Eine nicht-technische Person erstellt ohne Hilfe einen Kartensatz mit 2 Personen bis zum PDF.~~ Entfällt.
- [x] ~~Gefundene Hürden sind als neue Aufgaben erfasst.~~ Entfällt.

---

## M6 – Feinschliff (nach Bedarf)

### T6.1 Farbcodierung pro Gefühl
- [x] Jedes Gefühl hat in der Konfiguration eine Farbe; sie erscheint als Rand oder Farbfeld auf Vorder- und Rückseite. (Grundfarbe je Gruppe, eigener Ton je Gefühl, siehe `docs/kartendesign.md`)
- [x] ~~Farben sind auch in Graustufen unterscheidbar oder abschaltbar.~~ Entfällt: nur Farbdruck vorgesehen (Entscheidung vom 21.12.2026).

### ~~T6.2 Automatische Ähnlichkeitsprüfung~~ (gestrichen)
Entfällt (Entscheidung vom 21.12.2026): wird nicht gebraucht.
- [x] ~~Gesichtsähnlichkeit Referenz ↔ Gefühlsbild wird per Face-Embedding gemessen; Bilder unter einem Schwellwert werden einmal automatisch neu erzeugt.~~ Entfällt.
- [x] ~~Bei mehreren Personen wird zusätzlich geprüft, dass ein Bild der richtigen Person am ähnlichsten ist.~~ Entfällt.
- [x] ~~Schwellwert ist konfigurierbar und anhand der Spike-Bilder aus T1.4 begründet.~~ Entfällt.

### T6.3 Dokumentation
- [x] README beschreibt Installation, Vertex-Einrichtung (`.env`, Anmeldung, Claude im Model Garden), Web-UI, einen kompletten Lauf und den Druck. (21.12.2026; Druck ausführlich in `docs/druckanleitung.md`)
- [x] Anleitung, wie man das Gefühls-Set und Stile anpasst: `docs/anpassen.md` (21.12.2026; auch Altersstufen und was eine Änderung bei bestehenden Läufen neu erzeugt).

---

## Reihenfolge auf einen Blick

```
T0.1 → T0.2 → T0.3, T0.4, T0.6
T0.1 → T0.5 → T1.1 → T1.2 ─┐
       T0.4 + T0.6 → T1.3 ─┴→ T1.4 → T1.5 ─────────────┐
T0.2 → T2.1, T2.2 → T2.3 → T2.4 → T2.5                 │
                     └──────────────────────────────────┤
T0.5 → T3.1 → T3.2 → T3.3                               ├→ T4.3 → T4.4 → T4.5 → T4.6 → T4.7
T0.1 → T4.1 ────────────────────────────────────────────┤
T0.2 → T4.2 ────────────────────────────────────────────┘
T4.5 → T5.1 → T5.2 → T5.3 → T5.4 → T5.5 (T5.6 gestrichen)
```
