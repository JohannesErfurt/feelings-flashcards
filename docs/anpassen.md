# Gefühls-Set, Stile und Texte anpassen

Alle Inhalte liegen als YAML-Dateien unter `config/`. Nach jeder Änderung prüfen:

```
flashcards check-config
```

Der Befehl meldet Fehler mit Dateiname und Feld (z. B. `standard_32.yaml: Feld 'gefuehle.3.farbe': …`)
und bei Erfolg `OK: 32 Gefühle, 4 Stile, 4 Altersstufen.`

## Gefühls-Set (`config/emotions/standard_32.yaml`)

Ein Set enthält **genau 32 Gefühle** mit eindeutiger `id`. Die Reihenfolge zählt: Die Karten
werden reihum auf die Personen verteilt, deshalb wechseln sich die vier Gruppen in der Liste ab.

Aufbau eines Eintrags:

```yaml
  - id: wuetend                 # nur a–z, 0–9 und _; wird in Dateinamen und --regenerate benutzt
    adjektiv: wütend            # steht groß auf Vorder- und Rückseite
    gruppe: grundgefuehle       # grundgefuehle | sozial | zustaende | komplex
    farbe: "#E0443E"            # Randfarbe der Karte (siehe docs/kartendesign.md)
    pose: >                     # englisch, für das Bild: Mimik UND Körperhaltung
      angry expression, furrowed brows, clenched fists, stamping one foot
    beschreibung_standard:      # feste Erklärung auf der Rückseite, Ich-Form
      kita: "…"
      grundschule: "…"
      jugendliche: "…"
      erwachsene: "…"
    beispiel_hinweis: etwas wird kaputt gemacht oder weggenommen   # Auslöser fürs Beispiel
```

### Hinweise
- **`pose`:** Gefühle, die leicht verwechselt werden (wütend/frustriert/genervt,
  schüchtern/verlegen, traurig/enttäuscht), brauchen mindestens ein eigenes Merkmal der
  Körpersprache, sonst sehen die Bilder gleich aus.
- **`beschreibung_standard`:** Aufbau wie bei den vorhandenen Texten: wie es sich anfühlt,
  wann ich es spüre, warum es wichtig ist (bei Erwachsenen zusätzlich: was hilft). Die Länge
  ist je Altersstufe begrenzt (siehe unten); ein Test prüft das (`make test`).
- **`beispiel_hinweis`:** Daraus schreibt das Textmodell den persönlichen Satz „Wenn ich …“.
  Fällt das Modell aus, wird der Hinweis selbst als Beispiel gedruckt; er sollte also auch
  allein verständlich sein.
- **Adjektiv-Länge:** Die Schriftgröße des Adjektivs auf der Vorderseite richtet sich nach
  dem längsten Adjektiv in `standard_32` und ist für alle Karten gleich. Ein längeres Wort in
  `standard_32` macht alle Adjektive kleiner. In einem eigenen Set kann ein deutlich längeres
  Wort über den Rand laufen; dann die gerenderte Karte prüfen.
- **`beispiel_hinweis` und „zum Beispiel“:** Im Ersatztext wird „zum Beispiel“ durch „etwa“
  ersetzt, weil die Box schon „ZUM BEISPIEL“ heißt.

### Eigenes Set
Datei kopieren, z. B. `config/emotions/mein_set.yaml`, `name: mein_set` setzen und im Lauf
angeben: `gefuehle_set: mein_set` in der Lauf-Datei (siehe `examples/lauf.yaml`). Die
Web-Oberfläche verwendet immer `standard_32`; ein eigenes Set dort zu nutzen heißt,
`standard_32.yaml` selbst zu ändern.

## Stile (`config/styles/<id>.yaml`)

Jede Datei ist ein Stil; der Dateiname muss der `id` entsprechen.

```yaml
id: 3d
name: Weicher 3D-Animationsstil     # Anzeige in der Web-Oberfläche
prompt: >                           # englisch, beschreibt den Zeichenstil
  Soft 3D animated movie character style, rounded friendly proportions, …
negativ: >                          # was das Bild nicht enthalten soll
  photorealistic, photo, text, letters, watermark, …
hintergrund: Plain, solid, pure white background (#FFFFFF) …
```

- **Neuer Stil:** Datei anlegen, `flashcards check-config`. Er erscheint automatisch in der
  Web-Oberfläche. Ein Beispielbild dafür kommt nach `assets/stile/<id>.jpg` (kein Foto einer
  echten Person; eine KI-Figur genügt). Fehlt es, wird der Stil ohne Bild angezeigt.
- **Hintergrund** einfarbig weiß lassen: Die Karten haben eine helle Innenfläche, farbige
  Hintergründe wirken darauf unruhig.
- **Standardstil** ist `3d` (in `src/feelings_flashcards/models.py`, `Run.stil`, und in der
  Web-Oberfläche vorausgewählt).

## Altersstufen (`config/altersstufen.yaml`)

Je Stufe: Altersbereich, Regeln für die feste Erklärung (`max_saetze`,
`max_woerter_pro_satz`), Länge des persönlichen Beispiels (`beispiel_max_woerter`),
Erzählperspektive, Grundschriftgröße der Rückseite (`schriftgroesse_pt`) und Stilhinweise für
das Textmodell. Passt ein Text nicht auf die Karte, wird die Schrift schrittweise verkleinert;
reicht auch das nicht, wird das Standardbeispiel verwendet.

## Was eine Änderung kostet

Bestehende Läufe merken sich, woraus Bilder und Texte entstanden sind. Beim nächsten Aufruf
eines Laufs gilt:

| Geändert | Folge |
|---|---|
| irgendein Feld des gewählten Stils (auch nur `name`) | Referenzfiguren und alle Bilder des Laufs werden neu erzeugt |
| `pose` eines Gefühls | das Bild dieser Karte wird neu erzeugt |
| `adjektiv`, `beschreibung_standard` oder `beispiel_hinweis` | der Beispielsatz dieser Karte wird neu erzeugt |
| `farbe`, `gruppe`, Druckeinstellungen | nur neu gezeichnet, keine Anfrage an Google |

Neue Anfragen an Google kosten Geld und Kontingent. Bilder werden nie automatisch wiederholt;
ein abgelehntes Bild wird erst auf ausdrücklichen Wunsch neu angefragt.
