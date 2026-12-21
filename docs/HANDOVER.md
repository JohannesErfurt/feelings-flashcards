# Handover – Stand 21.12.2026

Zum Weitermachen in einer neuen Session. Zuerst lesen: `docs/PROJEKTPLAN.md`, `docs/AUFGABEN.md`
und `docs/druckanleitung.md`.

## Projekt in einem Absatz
„Feelings Flashcards“: Aus Fotos von 1–8 Personen (Alter, Geschlecht, kein Name) und einem Stil
entsteht ein druckfertiges PDF mit 32 Gefühlskarten (80 × 120 mm, 4 je A4, beidseitig, Rückseiten
gespiegelt). Bildmodell `gemini-nano-banana-2.1`, Textmodell `gemini-4-hydrogen` (Vertex AI).
Python 3.14, venv `.venv`, src-Layout, CLI `flashcards`, Web-Oberfläche Streamlit (`make dev`),
ruff (Zeilenlänge 100), pytest (188 Tests, zuletzt grün).

## Feste Regeln (vom Nutzer)
- **Vertex/Google:** Bei Abbruch nie automatisch denselben Prompt wiederholen (Kontosperre).
  Bild für Bild, wenig parallel, feste Pause 60 s zwischen Bildanfragen. Schlägt ein Bild fehl:
  erst den Grund prüfen und den Nutzer fragen. Nur 429 (Quota) darf mit dem nächsten Bild weitergehen.
  Ausnahme Blockade (Nutzerentscheidung 21.12.2026): Der Lauf macht mit den übrigen Karten weiter
  und versucht blockierte Bilder danach automatisch mit Prompt-Fassung 1 und 2 (je ein anderer
  Prompt, nie derselbe); was nach drei Prompts fehlt, wird angezeigt.
- Nur Nano Banana 2.1, kein Imagen. Leonies Foto nicht noch einmal versuchen.
- Echte Vertex-Läufe (T4.7) nur mit Freigabe des Nutzers.
- Commit/Push nur auf Anfrage. Nie committen: `.env`, Fotos (`spike_fotos/`), `output/`.
- Downloads brauchen ausdrückliche Erlaubnis. Die E-Mail-Adresse des Nutzers bleibt privat.

## Stand der Meilensteine
- M1–M5 erledigt (Pipeline, Web-Oberfläche, CLI). Offen aus früher: T4.7 echte Läufe,
  T3.1/T3.2-Entscheidungen, T3.3 Textprüfung, Comic-Beispielbild, T5.6 Nutzertest.
- **T2.5 Testdruck: erledigt am 21.12.2026.** Der Nutzer hat entschieden, anhand des Testbogens
  zu kalibrieren: `versatz_y_mm: 5` (Rückseite 5 mm tiefer). Kontrolldruck passt. Die Abschnitte
  „Das offene Rätsel“ und „Nächste Schritte“ unten sind damit Geschichte; die Ursache (vermutlich
  Farbmenge) wurde bewusst nicht weiter untersucht.

## Rückseitentexte (21.12.2026)
- T3.1/T3.2 entschieden: keine Wiederholung bei ungültiger Antwort, kein Kürzungsauftrag, direkt
  Fallback.
- Neuer Aufbau der Rückseite: feste Erklärung je Gefühl und Altersstufe in
  `config/emotions/standard_32.yaml` (`beschreibung_standard`, 128 Texte, Ich-Form), danach ein
  persönlicher Satz „Wenn ich …“ vom Textmodell für die Box „ZUM BEISPIEL“ (ohne Gefühlswort).
  Regeln in `config/altersstufen.yaml` (`max_saetze`/`max_woerter_pro_satz` für die Erklärung,
  `beispiel_max_woerter` für das Beispiel).
- T3.3 erledigt (21.12.2026): je eine Beispielperson pro Altersstufe, 4 × 32 Karten in
  `output/t3_3/neuer_aufbau_*`; der Nutzer hat alle Texte für in Ordnung befunden.
- Offen als Beobachtung: Bei Erwachsenen wird die Rückseitenschrift bis 9,5 pt verkleinert
  (Soll 11), bei der Grundschule bis 12,5 pt (Soll 16); ggf. beim Testdruck prüfen.

## Nicht committet (Arbeitsverzeichnis, Branch main)
`config/print.yaml`, `docs/AUFGABEN.md`, `src/feelings_flashcards/cli.py`,
`src/feelings_flashcards/layout.py`, `tests/test_render_layout.py`, neu: `docs/druckanleitung.md`,
`docs/HANDOVER.md`. Letzter Commit: `419be0f` (Makefile).

## Was in dieser Session für T2.5 gebaut wurde
- `layout.py`: `testkarte(settings, nr, seite)` (nummeriert, „vorne/hinten“, Pfeil „oben“, schwarzer
  Rahmen 3 mm innerhalb der Schnittkante); neue `kalibrier_pdf(settings, ziel, mit_korrektur)` mit
  Kreuzen, ±5-mm-Linealen auf der Rückseite an 5 Stellen, mm-Lineal 10–200 oben, Hinweistext.
- CLI: `flashcards calibrate [--mit-korrektur --ausgabe …]`, `flashcards testbogen`
  (32 nummerierte Karten, 16 Seiten).
- Tests dazu in `tests/test_render_layout.py`.
- `config/print.yaml`: `versatz_x_mm: -0.25`, `versatz_y_mm: 0` (Mittel aus der Kalibrierung vom 09.12.).

## Messergebnisse (HP Smart Tank 7000 Series, Normalpapier 80 g/m²)
- **Druckweg:** Über die HP-App am Handy ist es unbrauchbar (nur „Seite füllen“/„An Seite
  anpassen“, Lineal 185 bzw. 180 mm statt 190). **Vom PC aus Edge, Skalierung „Tatsächliche Größe“,
  beidseitig, lange Kante:** Lineal knapp 191 mm, Karten etwa 80,4–80,5 × 120 mm, Kalibrierung
  in x und y ≈ 0 (5 Kreuze übereinander).
- **Kalibrierseite (korrigiert), Abstand Papierkante → Kreuz, Soll 28,5 mm:** vorne oben 29, vorne
  unten 27,5; hinten oben 28,5, hinten unten 28,5. → in Ordnung.
- **Testbogen (farbig), Abstand Papierkante → schwarzer Rahmen, Soll 31,5 mm:**
  vorne oben 35,5 / unten 29; hinten oben 29,5 / unten 33,5. → Rückseite liegt oben etwa 6 mm und
  unten 4,5 mm höher als die Vorderseite. **Ziel (< 1,5 mm) nicht erfüllt.**
- Waagerecht (lange Kanten) liegen Vorder- und Rückseite exakt übereinander, Rückseiten liegen
  hinter der richtigen Vorderseite, Pfeile „oben“ stimmen.

## Das offene Rätsel
Die Dateien sind **in Ordnung** (am PDF nachgemessen und übereinandergelegt, siehe
`output/ueberlagerung.png`): In `kalibrierung_korrigiert.pdf` und `testbogen.pdf` liegen die Kreuze
bei 28,5 / 268,5 mm genau auf den Farbkanten, der schwarze Rahmen bei 31,4 / 265,3 mm, Vorder- und
Rückseite sind gleich hoch. Trotzdem zeigt der gedruckte Testbogen 4–6 mm senkrechten Versatz, die
Kalibrierseite nicht. Der Nutzer vermutete anfangs einen Rechenfehler, das ist laut Messung nicht der
Fall (Hinweis: einmal hatte ich fälschlich gesagt, die Farbe gehe über die Schnittkante hinaus; sie
endet exakt an der Schnittkante, der Beschnitt wird im PDF abgeschnitten).

Hypothesen: (a) Farbmenge/Papierfeuchte beim Tintenstrahl, (b) Edge/Treiber behandelt Seiten mit
großen Bildern anders (Rand, Zentrierung, „druckbarer Bereich“), (c) Ausreißer beim Einzug.
Auffällig: schon die **Vorderseite** war 3 mm zu tief, vor ihr wurde nichts gedruckt.

## Nächste Schritte
1. Der Nutzer hat `output/vergleich.pdf` gedruckt (Seite 1–2 Kalibrierseite, 3–4 Testbogen, ein
   Druckauftrag) und soll prüfen: Liegen bei aufeinandergelegten Blättern gegen das Licht die
   Kreuzmitten auf den **Ecken der Farbfläche** (4 Ecken, Abweichung in mm)? Und: liegen beim
   Testbogen allein die schwarzen Rahmen von Vorder- und Rückseite übereinander?
   **Ergebnis (21.12.):** Kalibrierseite: alle 5 Kreuze um x = +1 mm, y = −0,25 mm versetzt → passt.
   Testbogen im selben Auftrag: obere schwarze Rahmenkante vorne etwa 5 mm tiefer als hinten.
   → Der Versatz ist **reproduzierbar** und kommt **nicht** von getrennten Druckaufträgen. Am PDF
   nochmals geprüft: MediaBox/CropBox überall A4, keine Drehung, Kartenbilder exakt bei
   x 25/105/185 und y 28,5/148,5/268,5 mm (Rückseite um −0,25 mm in x) → PDF bleibt korrekt.
   Nächster Schritt: `output/testbogen_ohne_farbe.pdf` drucken (Fall „oben daneben“).
2. Je nach Ergebnis:
   - Kreuze passen: Versatz kam von getrennten Druckaufträgen; Testbogen neu drucken, nachmessen.
   - Oben daneben: `output/testbogen_ohne_farbe.pdf` drucken (gleicher Bogen ohne Farbflächen) und
     A/B auf beiden Seiten messen (Soll 31,5 mm). Ohne Farbe ok, mit Farbe nicht → Farbmenge;
     beide falsch → PDF-Aufbau/Edge-Eigenheit (z. B. Bilder als einzelne Seitenbilder, nach Alternative
     suchen); beide ok → Ausreißer.
   - Erst wenn der Versatz **reproduzierbar** ist, `versatz_y_mm` eintragen. Bisher bleibt er 0.
3. Danach T2.5 abhaken (die Zeile „Gemessen …“ in `docs/AUFGABEN.md` ist wieder offen) und Tabelle in
   `docs/druckanleitung.md` vervollständigen.
4. Später mit dem 160-g-Papier: Kalibrierseite neu drucken, prüfen, ob Duplex automatisch klappt (HP
   spezifiziert Normalpapier nur bis 105 g/m², Karten bis 200 g/m²), sonst manuell beidseitig.
5. Aufräumen: Hilfsdateien in `output/` (`messhilfe.png`, `ueberlagerung.png`, `vergleich.pdf`,
   `testbogen_ohne_farbe.pdf`) sind nicht für Git gedacht (`output/` ist ausgeschlossen).
6. Auf Wunsch committen (Druckvorlagen, Tests, `print.yaml`, Druckanleitung, Aufgabenliste).

## Nützliche Befehle
```powershell
.venv\Scripts\flashcards calibrate --mit-korrektur --ausgabe output/kalibrierung_korrigiert.pdf
.venv\Scripts\flashcards testbogen
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check src tests
```
PDFs lassen sich ohne Zusatzprogramme mit `pypdfium2` rendern (im venv installiert), um Positionen
in mm zu messen.
