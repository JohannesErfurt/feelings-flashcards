# Projektplan: Feelings Flashcards

Stand: 06.12.2026

## 1. Ziel

Ein Foto einer Person hochladen, optional ein paar Angaben zur Person machen, einen Illustrationsstil wählen – und am Ende ein druckfertiges PDF erhalten:

- **Vorderseite:** die Person illustriert im gewählten Stil, mit Mimik, Gestik und Körperhaltung des jeweiligen Gefühls; darunter das Adjektiv (z. B. „wütend“).
- **Rückseite:** kurze, verständliche Beschreibung des Gefühls und ein zur Person passendes Beispiel („Lena ist wütend, wenn ihr Turm aus Bauklötzen umgeworfen wird.“).
- **Export:** A4-Bögen mit mehreren Karten pro Seite, Vorder- und Rückseiten so angeordnet, dass ein doppelseitiger Druck die richtigen Rückseiten hinter die richtigen Vorderseiten legt. Danach nur noch entlang der Schnittmarken zuschneiden.

Die Gefühle und ihre Anzahl sind vorab festgelegt (konfigurierbares Set), die Pipeline läuft ohne Handarbeit durch, erlaubt aber, einzelne Karten neu zu erzeugen.

### Festgelegte Rahmenbedingungen

- **Kartengröße:** 80 × 120 mm (Hochformat), 4 Karten pro A4-Seite.
- **Bildgenerierung:** ausschließlich über **Google Vertex AI**. Fotos dürfen an Google übertragen werden.
- **Zielgruppe:** primär Kinder, aber auch Erwachsene. Zielgruppe und dargestellte Person sind voneinander unabhängig: Das Foto bestimmt, wer illustriert wird (Kind oder Erwachsener); die gewählte Zielgruppe bestimmt Gefühls-Set und Sprache der Rückseite.

## 2. Pipeline im Überblick

```
Foto + Personenangaben + Stil
        │
        ▼
[1] Eingabe prüfen & aufbereiten   (Gesicht erkennen, zuschneiden, Größe normieren)
        │
        ▼
[2] Charakter-Referenz erzeugen    (Person im Zielstil, neutraler Ausdruck, Ganzkörper)
        │
        ▼
[3] Gefühlsbilder erzeugen         (je Gefühl ein Bild, abgeleitet aus der Referenz)
        │
        ▼
[4] Rückseitentexte erzeugen       (Beschreibung + personalisiertes Beispiel)
        │
        ▼
[5] Karten rendern                 (Vorder-/Rückseite als Einzelkarte, 300 dpi)
        │
        ▼
[6] Druckbögen setzen              (A4, Raster, Schnittmarken, gespiegelte Rückseiten)
        │
        ▼
   cards_<name>.pdf  (+ Einzel-PNGs)
```

Jede Stufe schreibt ihre Ergebnisse in einen Projektordner (`output/<lauf-id>/…`). Eine Stufe wird nur neu ausgeführt, wenn sich ihre Eingaben geändert haben – so kostet das Neu-Erzeugen einer einzelnen Karte nur einen API-Aufruf.

### Warum eine Charakter-Referenz (Stufe 2)?

Das größte inhaltliche Risiko ist, dass die Person auf bis zu 20 Karten nicht gleich aussieht. Statt jedes Gefühl direkt aus dem Foto zu erzeugen, wird zuerst **eine** stilisierte Referenzfigur erzeugt (Frisur, Kleidung, Farben festgelegt). Diese Referenz wird geprüft und freigegeben und dient dann als Bildvorlage für alle Gefühlsbilder. Das hält Stil und Wiedererkennbarkeit über alle Karten konstant.

## 3. Bausteine & Technologieentscheidungen

| Baustein | Empfehlung | Alternativen / Bemerkung |
|---|---|---|
| Sprache | Python 3.12 | – |
| Bildgenerierung | **Google Vertex AI** über das SDK `google-genai` (`vertexai=True`). Modell per Konfiguration wählbar: Gemini-Bildmodell (Bildbearbeitung mit Referenzbildern, gut für Figurenkonsistenz) oder Imagen (Subject Customization) | Welches Vertex-Modell Standard wird, entscheidet der Test in M1. Die Schnittstelle `ImageProvider` bleibt, damit ein Modellwechsel innerhalb von Vertex nur eine Klasse betrifft. |
| Authentifizierung | Application Default Credentials (`gcloud auth application-default login`) oder Service-Account; Projekt-ID und Region in `.env` | Schlüsseldatei nie ins Repo |
| Texte (Rückseite) | LLM (Claude) mit festem Prompt pro Gefühl und Zielgruppe, strukturierte JSON-Ausgabe | Claude ist auch über Vertex AI verfügbar – dann läuft alles über ein Google-Cloud-Projekt. Fallback: Standardtexte aus der Gefühls-Konfiguration |
| Gesichtserkennung / Zuschnitt | `mediapipe` oder `opencv` | Dient nur zur Validierung („genau eine Person erkennbar?“) und zum Zuschnitt |
| Karten-Rendering | `Pillow` für Einzelkarten (PNG) | – |
| PDF-Satz | `reportlab` (reines Python, läuft problemlos unter Windows) | WeasyPrint (HTML/CSS-basiert, braucht unter Windows GTK) |
| Konfiguration | YAML-Dateien + `pydantic` zur Validierung | – |
| Oberfläche | Phase 1: CLI (`typer`); Phase 2: Web-UI mit `streamlit` oder `gradio` | Upload → Vorschau → einzelne Karten neu erzeugen → Export |
| Schriften | Eingebettete, frei lizenzierte Schrift (z. B. Atkinson Hyperlegible, Nunito) | Gut lesbar für Kinder |

## 4. Konfiguration

### 4.1 Gefühls-Sets (`config/emotions/<zielgruppe>_<anzahl>.yaml`)

Ein Set legt Anzahl und Reihenfolge der Karten fest. Da 4 Karten auf einen Bogen passen, sind Vielfache von 4 sinnvoll (keine leeren Plätze):

- `kinder_8.yaml` – Einstieg, 2 Bögen
- `kinder_20.yaml` – Standard, 5 Bögen
- `erwachsene_20.yaml` – Standard für Erwachsene, 5 Bögen

Gefühle, Pose-Beschreibungen und Standardtexte sind pro Zielgruppe eigenständig gepflegt. Ein Erwachsenen-Set kann auch für ein Kinderfoto verwendet werden und umgekehrt.

Pro Gefühl:

```yaml
- id: wuetend
  adjektiv: wütend
  pose: >
    angry facial expression, furrowed eyebrows, clenched teeth,
    fists clenched, tense shoulders, leaning forward
  beschreibung_standard: >
    Wenn ich wütend bin, fühlt sich mein Bauch heiß an und ich möchte
    am liebsten laut werden. Wut zeigt mir, dass etwas nicht fair ist.
  beispiel_hinweis: etwas wird kaputt gemacht oder weggenommen
```

Vorschläge:

- **Kinder, 8:** fröhlich, traurig, wütend, ängstlich, überrascht, angeekelt, stolz, müde.
- **Kinder, 20:** die 8 oben plus schüchtern, verlegen, gelangweilt, aufgeregt, enttäuscht, neugierig, ruhig, frustriert, eifersüchtig, einsam, mutig, verliebt.
- **Erwachsene, 20:** fröhlich, traurig, wütend, ängstlich, überrascht, angeekelt, stolz, beschämt, schuldig, gelangweilt, enttäuscht, neugierig, entspannt, frustriert, eifersüchtig, einsam, überfordert, dankbar, hoffnungsvoll, gestresst.

Gefühle, die sich leicht verwechseln (wütend/frustriert, schüchtern/verlegen), brauchen besonders deutliche Pose-Beschreibungen – ggf. mit Requisiten oder Körperhaltung statt nur Mimik.

### 4.2 Stile (`config/styles/*.yaml`)

Pro Stil: Name, Prompt-Baustein, Negativ-Hinweise, Hintergrund (z. B. einfarbig/weiß für sauberen Druck). Startauswahl:

- Kinderbuch-Aquarell
- Flache Vektorgrafik (klare Formen, kräftige Farben)
- Comic mit Konturlinien
- Weicher 3D-Animationsstil

### 4.3 Personenangaben (Eingabe)

Pflicht ist nur die **Zielgruppe** (`kinder` oder `erwachsene`); sie wählt das Standard-Set und die Sprache der Rückseite (kurze, einfache Sätze für Kinder; differenzierter für Erwachsene). Alles Weitere ist optional, verbessert aber die Rückseitenbeispiele:

- Name (oder Spitzname) und Alter
- Umfeld: Kita, Schule, Familie, Arbeit …
- Hobbys / Lieblingsdinge (z. B. „Fußball, Hund Bello, Lego“)
- Ansprache: Ich-Form („Ich bin wütend, wenn …“) oder dritte Person

### 4.4 Druckformat (`config/print.yaml`)

**Kartengröße: 80 × 120 mm, Hochformat. 4 Karten pro A4-Seite im 2 × 2-Raster.**

Rechnung (A4 = 210 × 297 mm): 2 × 80 mm = 160 mm Breite, 2 × 120 mm = 240 mm Höhe. Es bleiben 25 mm Rand links/rechts und 28,5 mm oben/unten – genug für Schnittmarken und den nicht bedruckbaren Rand üblicher Drucker. Die Karten stoßen aneinander, sodass ein Schnitt jeweils zwei Karten trennt (insgesamt nur 6 gerade Schnitte pro Bogen).

> Verworfen: Eine Mischung aus Hoch- und Querformat ergäbe 5 Karten pro Seite, erlaubt aber keine durchgehenden Schnitte und lässt fast keinen Rand.

Weitere Einstellungen: Beschnittzugabe (z. B. 2 mm), Schnittmarken an/aus, abgerundete Ecken (nur als Vorschau), Duplex-Modus (lange/kurze Kante), Versatzkorrektur in mm für Drucker, die Vorder- und Rückseite leicht verschoben drucken.

## 5. Kartenlayout & Druck

**Vorderseite:** Bild im Format 80 × 95 mm (ca. 945 × 1120 px bei 300 dpi; generiert im nächstliegenden Seitenverhältnis von Vertex, z. B. 3:4, und passend zugeschnitten), darunter das Adjektiv groß und zentriert, optional eine dezente Farbcodierung pro Gefühl (Randfarbe).

**Rückseite:** Adjektiv als Überschrift, 2–3 Sätze Beschreibung, ein Beispielsatz zur Person, optional kleines Symbol/Farbfeld des Gefühls.

**Duplex-Logik:** Beim Wenden über die lange Kante wird jede Zeile der Rückseite horizontal gespiegelt: Die Karte, die vorne oben links liegt, liegt hinten oben rechts. Das PDF enthält die Seiten abwechselnd (Vorderseite 1, Rückseite 1, Vorderseite 2, …), sodass man einfach „beidseitig, lange Kante“ druckt. Bei Kurze-Kante-Modus wird stattdessen vertikal gespiegelt.

**Kalibrierseite:** Eine optionale Testseite (Kreuze vorne und hinten) zeigt, ob der Drucker versetzt; der gemessene Versatz kommt in `print.yaml`.

## 6. Projektstruktur

```
feelings-flashcards/
├── config/
│   ├── emotions/        kinder_8.yaml, kinder_20.yaml, erwachsene_20.yaml
│   ├── styles/          aquarell.yaml, vektor.yaml, …
│   └── print.yaml
├── src/feelings_flashcards/
│   ├── models.py        Pydantic-Modelle (Person, Emotion, Style, Card, PrintSettings)
│   ├── input.py         Foto prüfen, Gesicht finden, zuschneiden
│   ├── providers/       image_base.py, vertex_gemini.py, vertex_imagen.py, text_claude.py
│   ├── prompts.py       Prompt-Bausteine für Referenz, Gefühle, Texte
│   ├── generate.py      Stufen 2–4 inkl. Caching
│   ├── render.py        Einzelkarten (Pillow)
│   ├── layout.py        A4-Bögen, Schnittmarken, Spiegelung (reportlab)
│   ├── pipeline.py      Orchestrierung der Stufen
│   ├── cli.py           `flashcards create foto.jpg --zielgruppe kinder --style aquarell --set kinder_20`
│   └── app.py           Web-UI (Phase 2)
├── assets/fonts/
├── tests/
├── output/              (git-ignoriert)
├── .env.example         GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION, Modellnamen
└── pyproject.toml
```

## 7. Meilensteine

| # | Meilenstein | Ergebnis | Abnahmekriterium |
|---|---|---|---|
| **M0** | Grundgerüst | `pyproject.toml`, Paketstruktur, Konfig-Modelle, Gefühls-Sets (Kinder 8/20, Erwachsene 20), Stile, Vertex-Zugang eingerichtet | `pytest` läuft, Konfigs werden validiert, Test-Aufruf an Vertex klappt |
| **M1** | Bild-Machbarkeit auf Vertex (Spike) | Skript, das aus einem Kinder- und einem Erwachsenenfoto je eine Referenzfigur und 3 Gefühle (fröhlich, traurig, wütend) in 2 Stilen erzeugt – mit Gemini-Bildmodell und Imagen auf Vertex | Entscheidung für das Vertex-Modell anhand Ähnlichkeit, Stiltreue, Lesbarkeit des Gefühls, Kosten; geklärt, ob Kinderfotos ohne Einschränkung verarbeitet werden |
| **M2** | Druck-Layout (unabhängig von M1) | Rendering + PDF mit Platzhalterbildern, 2 × 2-Raster 80 × 120 mm, Schnittmarken, gespiegelten Rückseiten, Kalibrierseite | Testdruck: Karten messen 80 × 120 mm, Rückseiten sitzen hinter den richtigen Vorderseiten, Versatz < 1,5 mm |
| **M3** | Texte | Rückseitentexte per LLM aus Personenangaben, je Zielgruppe eigene Prompts, Fallback auf Standardtexte | Texte für Kinder einfach, für Erwachsene differenziert; max. Länge passt aufs Kartenformat |
| **M4** | End-to-End-CLI | `flashcards create …` erzeugt aus Foto direkt das PDF; Caching; `--regenerate wuetend` | Ein Durchlauf mit 20 Karten ohne manuelle Eingriffe, für beide Zielgruppen |
| **M5** | Web-UI | Upload, Stilwahl, Personenangaben, Vorschau aller Karten, einzelne Karte neu erzeugen, PDF-Download | Nicht-technische Person kann Karten ohne Hilfe erstellen |
| **M6** | Feinschliff | weitere Stile/Sets, Farbcodierung, Qualitätsprüfung, Doku | – |

M1 und M2 können parallel bearbeitet werden; M1 ist der kritische Pfad, weil die Wahl des Bildanbieters alles Weitere beeinflusst.

## 8. Qualitätssicherung

- **Automatische Prüfungen:** genau ein Gesicht im Eingabefoto, Mindestauflösung; generiertes Bild hat die erwartete Größe; Text passt in das Textfeld (sonst kürzen lassen).
- **Optional:** Gesichtsähnlichkeit Referenz ↔ Gefühlsbild per Face-Embedding messen und Ausreißer automatisch neu erzeugen.
- **Menschliche Freigabe:** Referenzfigur bestätigen, bevor die restlichen Bilder erzeugt werden; Vorschau aller Karten vor dem Export.
- **Tests:** Layout-Tests (Positionen, Spiegelung) sind rein deterministisch und gut automatisiert testbar; Bildanbieter werden in Tests gemockt.

## 9. Risiken

| Risiko | Auswirkung | Gegenmaßnahme |
|---|---|---|
| Person sieht nicht auf allen Karten gleich aus | Karten wirken nicht „persönlich“ | Referenzfigur-Ansatz, fester Seed, Ähnlichkeitsprüfung, einzelne Karten neu erzeugen |
| Gefühl nicht eindeutig erkennbar | Karten verfehlen den Zweck | Übertriebene Pose-Beschreibungen, Körpersprache statt nur Mimik, Testrunde mit echten Nutzern |
| Vertex blockiert oder beschränkt die Darstellung von Kindern (Sicherheitsfilter, bei Imagen z. B. die Einstellung `person_generation`, deren Stufe für Minderjährige ggf. erst freigeschaltet werden muss) | Kernfall „Kinderkarten“ blockiert | In M1 zuerst mit einem Kinderfoto testen; beide Vertex-Modelle prüfen; ggf. Freischaltung bei Google beantragen; Prompts ohne problematische Formulierungen |
| Datenschutz (Fotos, ggf. von Kindern, gehen an Google) | rechtliche/ethische Probleme | Einwilligung der Abgebildeten bzw. Eltern einholen, Vertex-Region in der EU wählen (z. B. `europe-west4`), Fotos nach dem Lauf löschen (Option) |
| Drucker versetzt Vorder-/Rückseite | Rückseiten verrutscht | Kalibrierseite, Versatzkorrektur, Beschnittzugabe, kein Rand bis an die Schnittkante |
| API-Kosten | bei vielen Durchläufen spürbar | Caching, nur geänderte Karten neu erzeugen; Kosten pro Kartensatz in M1 messen |

## 10. Offene Fragen

Geklärt: Kartengröße (80 × 120 mm), Bildgenerierung (Vertex AI), Fotos an Google erlaubt, Zielgruppen (Kinder primär, Erwachsene unabhängig davon möglich).

1. **Altersgruppe Kinder:** Eher Kita (3–6) oder Grundschule (6–10)? Beeinflusst Länge und Wortwahl der Rückseite.
2. **Gefühls-Sets:** Passen die Vorschläge in 4.1, oder gibt es eine Vorlage (z. B. aus Kita/Therapie)?
3. **Google-Cloud-Projekt:** Gibt es schon ein Projekt mit aktiviertem Vertex AI und Abrechnung? Welche Region?
4. **Texte:** Claude direkt oder über Vertex AI (ein Konto für alles)?
5. **Nutzung:** Nur für dich selbst (CLI reicht) oder auch für andere (Web-UI nötig)?
6. **Mehrere Personen:** Später auch Karten mit zwei Personen oder Familien-Sets?
