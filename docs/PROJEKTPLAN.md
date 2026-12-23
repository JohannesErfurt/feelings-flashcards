# Projektplan: Feelings Flashcards

Stand: 06.12.2026

## 1. Ziel

Über eine Web-Oberfläche Fotos von einer oder mehreren Personen hochladen, je Person Alter und Geschlecht angeben, einen Illustrationsstil wählen – und am Ende ein druckfertiges PDF mit 32 Gefühlskarten erhalten:

- **Vorderseite:** eine Person illustriert im gewählten Stil, mit Mimik, Gestik und Körperhaltung des jeweiligen Gefühls; darunter das Adjektiv (z. B. „wütend“).
- **Rückseite:** Beschreibung des Gefühls und ein zur Person passendes Beispiel, in Länge und Wortwahl an das Alter der Person angepasst („Ich bin wütend, wenn jemand meinen Turm aus Bauklötzen umwirft.“).
- **Export:** A4-Bögen mit 4 Karten pro Seite, Vorder- und Rückseiten so angeordnet, dass ein doppelseitiger Druck die richtigen Rückseiten hinter die richtigen Vorderseiten legt. Danach nur noch entlang der Schnittmarken zuschneiden.

Die Pipeline läuft ohne Handarbeit durch, erlaubt aber, einzelne Karten neu zu erzeugen.

### Festgelegte Rahmenbedingungen

- **Kartenanzahl:** immer **32 Karten** (32 Gefühle), unabhängig vom Alter → 8 A4-Bögen.
- **Kartengröße:** 80 × 120 mm (Hochformat), 4 Karten pro A4-Seite.
- **Bild und Text:** ausschließlich über **Google Vertex AI** (Projekt vorhanden, Region `global`). Bilder mit einem Vertex-Bildmodell, Texte mit Claude über Vertex AI. Fotos dürfen an Google übertragen werden.
- **Altersstufen:** Aus dem angegebenen Alter wird eine von vier Stufen abgeleitet (Abschnitt 4.3). Sie steuert Länge und Wortwahl der Rückseite. Das Foto bestimmt, wer illustriert wird.
- **Mehrere Personen:** möglich. Jede Person bekommt eine eigene Referenzfigur, die 32 Karten werden gleichmäßig auf die Personen verteilt, eine Person pro Karte (Abschnitt 4.5).
- **Personen:** 1 bis 8 je Kartensatz; es wird kein Name erfasst, die Rückseiten sind in Ich-Form.
- **Oberfläche:** Web-UI, weil auch andere die Karten erstellen sollen. Sie läuft vorerst **nur lokal** (`localhost`), ohne Anmeldung und Mehrbenutzerbetrieb. Eine CLI gibt es zusätzlich für Entwicklung und Tests.

## 2. Pipeline im Überblick

```
Fotos + Angaben je Person (Alter, Geschlecht) + Stil
        │
        ▼
[1] Eingabe prüfen & aufbereiten   je Person: Gesicht erkennen, zuschneiden, Altersstufe ableiten
        │
        ▼
[2] Charakter-Referenzen erzeugen  je Person eine Figur im Zielstil, neutraler Ausdruck → Freigabe
        │
        ▼
[3] Karten zuteilen                32 Gefühle gleichmäßig auf die Personen verteilen
        │
        ▼
[4] Gefühlsbilder erzeugen         je Karte ein Bild aus der Referenz der zugeteilten Person
        │
        ▼
[5] Rückseitentexte erzeugen       Beschreibung + Beispiel, passend zu Person und Altersstufe
        │
        ▼
[6] Karten rendern                 Vorder-/Rückseite als Einzelkarte, 300 dpi
        │
        ▼
[7] Druckbögen setzen              8 × A4, Raster, Schnittmarken, gespiegelte Rückseiten
        │
        ▼
   gefuehlskarten.pdf (+ Einzel-PNGs)
```

Jede Stufe schreibt ihre Ergebnisse in einen Ordner pro Lauf (`output/<lauf-id>/…`). Eine Stufe wird nur neu ausgeführt, wenn sich ihre Eingaben geändert haben – so kostet das Neu-Erzeugen einer einzelnen Karte nur einen API-Aufruf.

### Warum Charakter-Referenzen (Stufe 2)?

Das größte inhaltliche Risiko ist, dass eine Person auf ihren Karten nicht gleich aussieht. Statt jedes Gefühl direkt aus dem Foto zu erzeugen, wird je Person zuerst **eine** stilisierte Referenzfigur erzeugt (Frisur, Kleidung, Farben festgelegt). Diese Referenz wird in der Oberfläche geprüft und freigegeben und dient dann als Bildvorlage für alle Karten dieser Person. Bei mehreren Personen sorgt derselbe Stil-Baustein dafür, dass alle Figuren zusammenpassen.

## 3. Bausteine & Technologieentscheidungen

| Baustein | Entscheidung | Bemerkung |
|---|---|---|
| Sprache | Python 3.12 | – |
| Bildgenerierung | **Vertex AI** über das SDK `google-genai` (`vertexai=True`, Region `global`). Modell per `.env` wählbar: Gemini-Bildmodell (Bildbearbeitung mit Referenzbildern) oder Imagen (Subject Customization) | Welches Modell Standard wird, entscheidet der Test in M1. Die Schnittstelle `ImageProvider` kapselt das Modell. |
| Texte (Rückseite) | **Claude über Vertex AI** (`anthropic`-SDK, Client `AnthropicVertex`), strukturierte JSON-Ausgabe, Prompt je Altersstufe | Claude muss im Model Garden des Projekts aktiviert sein. Fallback: Standardtexte aus der Konfiguration |
| Konfiguration Vertex | `.env` mit `VERTEX_AI_PROJECT_ID`, `VERTEX_AI_LOCATION=global`, `VERTEX_AI_IMAGE_MODEL`, `VERTEX_AI_TEXT_MODEL` | `.env` ist git-ignoriert, Vorlage in `.env.example` |
| Authentifizierung | Application Default Credentials (`gcloud auth application-default login`), für den Serverbetrieb ein Service-Account | Schlüsseldatei nie ins Repo |
| Gesichtserkennung / Zuschnitt | `mediapipe` oder `opencv` | Prüft „genau eine Person je Foto“ und schneidet zu |
| Karten-Rendering | `Pillow` (PNG je Karte) | – |
| PDF-Satz | `reportlab` (reines Python, läuft problemlos unter Windows) | – |
| Konfiguration | YAML-Dateien + `pydantic` | – |
| Oberfläche | **Web-UI** mit `streamlit` (schnell gebaut, Upload, dynamische Personenliste, Bildvorschau), lauscht nur auf `localhost`; zusätzlich CLI (`typer`) | Ein späterer Betrieb im Netzwerk oder Internet bräuchte Anmeldung, getrennte Nutzerdaten und Kostenlimits |
| Schriften | Eingebettete, frei lizenzierte Schrift (z. B. Atkinson Hyperlegible, Nunito) | Gut lesbar für Kinder |

## 4. Konfiguration

### 4.1 Gefühls-Set (`config/emotions/standard_32.yaml`)

Ein Set mit genau **32 Gefühlen**, für alle Altersstufen gleich. Die Altersstufe ändert nur die Texte, nicht die Auswahl.

Pro Gefühl:

```yaml
- id: wuetend
  adjektiv: wütend
  pose: >
    angry facial expression, furrowed eyebrows, clenched teeth,
    fists clenched, tense shoulders, leaning forward
  beschreibung_standard:
    kita: Ich bin wütend. Mein Bauch wird ganz heiß.
    grundschule: >
      Wenn ich wütend bin, wird mir heiß und ich möchte laut werden.
      Wut zeigt mir, dass etwas nicht fair ist.
    jugendliche: …
    erwachsene: …
  beispiel_hinweis: etwas wird kaputt gemacht oder weggenommen
```

**Die 32 Gefühle (beschlossen am 06.12.2026):**

| Grundgefühle | Soziale Gefühle | Zustände | Komplexere Gefühle |
|---|---|---|---|
| fröhlich | schüchtern | müde | enttäuscht |
| traurig | verlegen | gelangweilt | frustriert |
| wütend | stolz | aufgeregt | eifersüchtig |
| ängstlich | einsam | ruhig | beschämt |
| überrascht | verliebt | nervös | schuldig |
| angeekelt | dankbar | gestresst | überfordert |
| neugierig | beleidigt | verwirrt | hoffnungsvoll |
| mutig | genervt | zufrieden | erleichtert |

Gefühle, die sich leicht verwechseln (wütend/frustriert/genervt, schüchtern/verlegen, traurig/enttäuscht), brauchen besonders deutliche Pose-Beschreibungen – mit Körperhaltung und ggf. Requisiten statt nur Mimik.

### 4.2 Stile (`config/styles/*.yaml`)

Pro Stil: Name, Prompt-Baustein, Negativ-Hinweise, Hintergrund (einfarbig hell für sauberen Druck). Startauswahl:

- Kinderbuch-Aquarell
- Flache Vektorgrafik (klare Formen, kräftige Farben)
- Comic mit Konturlinien
- Weicher 3D-Animationsstil

### 4.3 Angaben je Person und Altersstufen

Eingabe je Person in der Web-UI:

| Feld | Pflicht | Verwendung |
|---|---|---|
| Foto | ja | Referenzfigur |
| Alter (Jahre) | ja | Altersstufe; geht auch in den Bild-Prompt („5-year-old“), damit die Figur altersgerecht wirkt |
| Geschlecht (männlich / weiblich / divers) | ja | Bild-Prompt; in den Texten nur, wo die Grammatik es verlangt |

**Kein Name (Entscheidung vom 06.12.2026):** Ein Name wird vorerst nicht erfasst. Die Rückseiten sind für alle Altersstufen in der Ich-Form geschrieben („Ich bin wütend, wenn mein Turm umgeworfen wird.“). In der Oberfläche heißen die Personen „Person 1“, „Person 2“ … und werden mit einem Vorschaubild ihres Fotos angezeigt. Das Datenmodell lässt Platz, um später ein optionales Namensfeld zu ergänzen.

Zusätzlich je Person optional (bis 23.12.2026 je Lauf): Hobbys/Lieblingsdinge und Umfeld (Kita, Schule, Familie, Arbeit) für passendere Beispiele.

**Altersstufen** (`config/altersstufen.yaml`):

| Stufe | Alter | Rückseite |
|---|---|---|
| `kita` | 2–5 Jahre | wird vorgelesen: 1–2 sehr kurze Sätze (≤ 8 Wörter), Ich-Form, konkrete Alltagssituation, Körpergefühl („Mein Bauch kribbelt.“) |
| `grundschule` | 6–10 Jahre | zum Selbstlesen: 2–3 Sätze (≤ 12 Wörter), einfache Wörter, Beispiel aus Schule, Freunden, Familie |
| `jugendliche` | 11–15 Jahre | 3 Sätze, nicht kindlich, Situationen aus Schule, Freundeskreis, Hobbys, Online-Welt |
| `erwachsene` | ab 16 Jahre | 3–4 Sätze, differenziert, Körperempfindung, Auslöser und ein Hinweis zum Umgang mit dem Gefühl |

Alter unter 2 wird abgelehnt. Die Stufe wird je Person bestimmt: Bei einer Familie bekommt das Kita-Kind Kita-Texte, die Mutter Erwachsenen-Texte.

### 4.4 Druckformat (`config/print.yaml`)

**Kartengröße: 80 × 120 mm, Hochformat. 4 Karten pro A4-Seite im 2 × 2-Raster, 32 Karten = 8 Bögen (16 Seiten mit Rückseiten).**

Rechnung (A4 = 210 × 297 mm): 2 × 80 mm = 160 mm Breite, 2 × 120 mm = 240 mm Höhe. Es bleiben 25 mm Rand links/rechts und 28,5 mm oben/unten – genug für Schnittmarken und den nicht bedruckbaren Rand üblicher Drucker. Die Karten stoßen aneinander, sodass ein Schnitt jeweils zwei Karten trennt (6 gerade Schnitte pro Bogen).

> Verworfen: Eine Mischung aus Hoch- und Querformat ergäbe 5 Karten pro Seite, erlaubt aber keine durchgehenden Schnitte und lässt fast keinen Rand.

Weitere Einstellungen: Beschnittzugabe (z. B. 2 mm), Schnittmarken an/aus, Duplex-Modus (lange/kurze Kante), Versatzkorrektur in mm für Drucker, die Vorder- und Rückseite leicht verschoben drucken.

### 4.5 Mehrere Personen

- **1 bis 8 Personen** je Lauf (bei 8 Personen hat jede noch 4 Karten).
- Für jede Person wird eine eigene Referenzfigur erzeugt und einzeln freigegeben.
- **Verteilung:** Die 32 Gefühle werden in Reihenfolge des Sets reihum auf die Personen verteilt (Gefühl 1 → Person 1, Gefühl 2 → Person 2, …). So bekommt jede Person eine Mischung aus einfachen und komplexen Gefühlen.
- Ist 32 nicht durch die Personenzahl teilbar, unterscheiden sich die Kartenzahlen um höchstens 1 (3 Personen → 11/11/10).
- Die Verteilung ist deterministisch (gleiche Eingabe → gleiche Zuteilung). In der Web-UI kann man einzelne Karten einer anderen Person zuweisen.
- Rückseite und Altersstufe richten sich immer nach der Person auf der jeweiligen Karte.

## 5. Kartenlayout & Druck

**Vorderseite:** Bild im Format 80 × 95 mm (945 × 1122 px bei 300 dpi; generiert im nächstliegenden Seitenverhältnis des Modells, z. B. 3:4, und passend zugeschnitten), darunter das Adjektiv groß und zentriert, optional eine dezente Farbcodierung pro Gefühl (Randfarbe).

**Rückseite:** Adjektiv als Überschrift, Beschreibung, ein Beispielsatz zur Person, optional kleines Symbol/Farbfeld des Gefühls. Schriftgröße je Altersstufe (Kita und Grundschule größer).

**Duplex-Logik:** Beim Wenden über die lange Kante wird jede Zeile der Rückseite horizontal gespiegelt: Die Karte, die vorne oben links liegt, liegt hinten oben rechts. Das PDF enthält die Seiten abwechselnd (Vorderseite 1, Rückseite 1, Vorderseite 2, …), sodass man einfach „beidseitig, lange Kante“ druckt. Im Kurze-Kante-Modus wird stattdessen vertikal gespiegelt.

**Kalibrierseite:** Eine optionale Testseite (Kreuze vorne und hinten) zeigt, ob der Drucker versetzt; der gemessene Versatz kommt in `print.yaml`.

## 6. Projektstruktur

```
feelings-flashcards/
├── config/
│   ├── emotions/        standard_32.yaml
│   ├── styles/          aquarell.yaml, vektor.yaml, …
│   ├── altersstufen.yaml
│   └── print.yaml
├── src/feelings_flashcards/
│   ├── models.py        Pydantic-Modelle (Person, Altersstufe, Emotion, Style, Card, Run, PrintSettings)
│   ├── settings.py      Laden der .env (VERTEX_AI_*)
│   ├── input.py         Foto prüfen, Gesicht finden, zuschneiden
│   ├── assignment.py    Verteilung der Gefühle auf Personen
│   ├── providers/       image_base.py, vertex_gemini.py, vertex_imagen.py, text_claude_vertex.py
│   ├── prompts.py       Prompt-Bausteine für Referenz, Gefühle, Texte je Altersstufe
│   ├── generate.py      Stufen 2, 4, 5 inkl. Caching
│   ├── render.py        Einzelkarten (Pillow)
│   ├── layout.py        A4-Bögen, Schnittmarken, Spiegelung (reportlab)
│   ├── pipeline.py      Orchestrierung der Stufen
│   ├── cli.py           `flashcards create lauf.yaml`
│   └── webapp.py        Web-UI (streamlit)
├── assets/fonts/
├── tests/
├── output/              (git-ignoriert)
├── .env                 (git-ignoriert) VERTEX_AI_PROJECT_ID, VERTEX_AI_LOCATION, Modelle
├── .env.example
└── pyproject.toml
```

## 7. Meilensteine

| # | Meilenstein | Ergebnis | Abnahmekriterium |
|---|---|---|---|
| **M0** | Grundgerüst | `pyproject.toml`, Paketstruktur, Konfig-Modelle, Altersstufen, 32er-Set, Stile, Vertex-Zugang | `pytest` läuft, Konfigs werden validiert, Test-Aufrufe für Bild und Text an Vertex klappen |
| **M1** | Bild-Machbarkeit auf Vertex (Spike) | Referenzfigur und 3 Gefühle für je ein Foto pro Altersstufe in 2 Stilen, mit Gemini-Bildmodell und Imagen | Entscheidung für das Bildmodell anhand Ähnlichkeit, Stiltreue, Lesbarkeit des Gefühls, Kosten; geklärt, ob Kinderfotos ohne Einschränkung verarbeitet werden |
| **M2** | Druck-Layout (unabhängig von M1) | Rendering + PDF mit Platzhalterbildern, 2 × 2-Raster, 8 Bögen, Schnittmarken, gespiegelte Rückseiten, Kalibrierseite | Testdruck: Karten messen 80 × 120 mm, Rückseiten sitzen hinter den richtigen Vorderseiten, Versatz < 1,5 mm |
| **M3** | Texte | Rückseitentexte mit Claude über Vertex, je Altersstufe eigene Prompts, Fallback auf Standardtexte | Texte passen zur Altersstufe und aufs Kartenformat |
| **M4** | Durchgängige Pipeline | Eine oder mehrere Personen → Verteilung → PDF; Caching; einzelne Karten neu erzeugen; per CLI bedienbar | 32 Karten ohne manuelle Eingriffe außer der Referenzfreigabe, mit 1 und mit 4 Personen |
| **M5** | Web-UI | Personen anlegen (Foto, Alter, Geschlecht), lokal auf `localhost`, Stil wählen, Referenzen freigeben, Vorschau, Karten neu erzeugen/umverteilen, PDF-Download | Nicht-technische Person erstellt ohne Hilfe einen Kartensatz |
| **M6** | Feinschliff | weitere Stile, Farbcodierung, Ähnlichkeitsprüfung, Doku, ggf. optionales Namensfeld oder Betrieb im Netzwerk | – |

M1, M2 und M3 können parallel bearbeitet werden; M1 ist der kritische Pfad, weil die Wahl des Bildmodells alles Weitere beeinflusst.

## 8. Qualitätssicherung

- **Automatische Prüfungen:** genau ein Gesicht je Eingabefoto, Mindestauflösung; generiertes Bild hat die erwartete Größe; Text passt in das Textfeld (sonst kürzen lassen); 32 Karten vollständig.
- **Optional:** Gesichtsähnlichkeit Referenz ↔ Gefühlsbild per Face-Embedding messen und Ausreißer automatisch neu erzeugen.
- **Menschliche Freigabe:** Referenzfigur jeder Person bestätigen, bevor deren Karten erzeugt werden; Vorschau aller Karten vor dem Export.
- **Tests:** Layout und Verteilung sind deterministisch und gut automatisiert testbar; Vertex-Aufrufe werden in Tests gemockt.

## 9. Risiken

| Risiko | Auswirkung | Gegenmaßnahme |
|---|---|---|
| Person sieht nicht auf allen Karten gleich aus | Karten wirken nicht „persönlich“ | Referenzfigur-Ansatz, fester Seed, Ähnlichkeitsprüfung, einzelne Karten neu erzeugen |
| Mehrere Personen wirken stilistisch uneinheitlich | Kartensatz wirkt zusammengewürfelt | Gleicher Stil-Baustein und gleiche Hintergrundvorgabe für alle; Referenzen nebeneinander in der Freigabe zeigen |
| Gefühl nicht eindeutig erkennbar | Karten verfehlen den Zweck | Übertriebene Pose-Beschreibungen, Körpersprache statt nur Mimik, Testrunde mit echten Nutzern |
| Vertex blockiert oder beschränkt die Darstellung von Kindern (Sicherheitsfilter, bei Imagen z. B. die Einstellung `person_generation`, deren Stufe für Minderjährige ggf. erst freigeschaltet werden muss) | Kernfall „Kinderkarten“ blockiert | In M1 zuerst mit Kinderfotos testen; beide Vertex-Modelle prüfen; ggf. Freischaltung bei Google beantragen |
| Datenschutz (Fotos, ggf. von Kindern, gehen an Google; Region `global` garantiert keine Verarbeitung in der EU) | rechtliche/ethische Probleme, v. a. bei Nutzung durch andere | Einwilligung der Abgebildeten bzw. Eltern in der Web-UI abfragen, Fotos nach dem Lauf löschen (Option), Datenschutzhinweis; bei Bedarf auf EU-Region umstellen (nur `.env`) |
| Claude ist im Vertex-Projekt nicht aktiviert oder nicht in `global` verfügbar | Keine personalisierten Texte | In M0 prüfen; Fallback auf Standardtexte |
| Drucker versetzt Vorder-/Rückseite | Rückseiten verrutscht | Kalibrierseite, Versatzkorrektur, Beschnittzugabe |
| API-Kosten (32 Bilder + Referenzen + 32 Texte je Satz) | bei vielen Durchläufen spürbar | Caching, nur geänderte Karten neu erzeugen; Kosten pro Kartensatz in M1 messen |

## 10. Entscheidungen und offene Fragen

Alle Fragen sind geklärt (Stand 06.12.2026):

| Thema | Entscheidung |
|---|---|
| Kartengröße | 80 × 120 mm, 4 pro A4-Seite |
| Kartenanzahl / Gefühle | 32, Set aus Abschnitt 4.1 |
| Dienste | Vertex AI für Bild und Text (Claude), Region `global`; Fotos an Google erlaubt |
| Altersstufen | Kita 2–5, Grundschule 6–10, Jugendliche 11–15, ab 16 |
| Angaben je Person | Foto, Alter, Geschlecht; vorerst kein Name, Rückseiten in Ich-Form |
| Personen | 1 bis 8, Karten reihum verteilt |
| Oberfläche | Web-UI, vorerst nur lokal auf `localhost` |

Später möglich: optionales Namensfeld, Betrieb im Netzwerk oder Internet (dann mit Anmeldung, getrennten Nutzerdaten und Kostenlimits).
