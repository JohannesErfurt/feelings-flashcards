# Druckanleitung

Kartensätze werden auf A4 gedruckt, 4 Karten je Seite, beidseitig. Nach dem Druck schneidet
man entlang der Schnittmarken (6 gerade Schnitte je Bogen).

## Einstellungen im Druckdialog
- Papier: A4, Hochformat
- Beidseitig, **Spiegelung an der langen Kante** („Lange Kante binden“)
- Skalierung **100 %** bzw. „Tatsächliche Größe“, **nicht** „An Seite anpassen“
- Empfohlen: Papier ab 160 g/m², damit die Karten stabil sind und wenig durchscheinen

## Drucker kalibrieren (einmal je Drucker)
1. `flashcards calibrate` erzeugt `output/kalibrierung.pdf` (2 Seiten).
2. Mit den Einstellungen oben beidseitig drucken.
3. Vorderseite: Das Lineal oben muss von 10 bis 200 genau 190 mm messen. Sonst ist die
   Skalierung nicht 100 %.
4. Rückseite gegen ein Fenster halten. An den 5 Messstellen ablesen, wo das durchscheinende
   Kreuz der Vorderseite das waagerechte (x) und das senkrechte (y) Lineal schneidet.
5. Mittelwerte mit Vorzeichen in `config/print.yaml` eintragen (`versatz_x_mm`, `versatz_y_mm`).
6. Kontrolle: `flashcards calibrate --mit-korrektur --ausgabe output/kalibrierung_korrigiert.pdf`
   drucken; jetzt sollte überall etwa 0 abzulesen sein (Ziel: unter 1,5 mm).

## Testdruck
`flashcards testbogen` erzeugt `output/testbogen.pdf` mit 32 nummerierten Karten (16 Seiten).
Für die Prüfung reichen die ersten beiden Seiten (Bogen 1). Prüfen:
- Hinter Karte 1 „vorne“ liegt Karte 1 „hinten“, ebenso für 2, 3 und 4.
- Der Pfeil „oben“ zeigt auf beiden Seiten in dieselbe Richtung.
- Nach dem Zuschneiden misst jede Karte 80 × 120 mm (± 0,5 mm).
- Der Rahmen liegt rundum etwa 3 mm innerhalb der Schnittkante, vorne und hinten gleich.

## Häufiger Fehler: Karten zu klein
Sind die Karten etwa 78 × 116 mm statt 80 × 120 mm (das Lineal misst 185 statt 190 mm), druckt
der Drucker verkleinert, meist um 2–4 %. Dann ist im Druckdialog „An Seite anpassen“,
„Auf druckbaren Bereich verkleinern“ oder „Übergroße Seiten verkleinern“ aktiv. Auf
„Tatsächliche Größe“ bzw. 100 % stellen und auch in den Druckereigenschaften (Treiber) eine
Skalierung oder „An Papier anpassen“ ausschalten. Die Software gleicht das bewusst nicht aus.

## Gemessen

### 1. Testdruck am 09.12.2026

| Angabe | Wert |
|---|---|
| Drucker | HP Smart Tank 7000 Series |
| Papier | Normalpapier 80 g/m² |
| Druckdialog (Duplex, Skalierung) | HP-App am Handy, „An Seite anpassen“: Skalierung **nicht** 100 % |
| Lineal 10–200 mm gemessen | 185 mm statt 190 mm → Druck auf etwa 97,4 % verkleinert |
| Kartengröße nach dem Schnitt | 78 × 116 mm statt 80 × 120 mm (passt zur Verkleinerung) |
| Rückseiten hinter den richtigen Vorderseiten | ja, Pfeile „oben“ stimmen überein |
| Versatz vor Korrektur (x / y in mm) | links oben −0,75 / 0; rechts oben −0,75 / 0; Mitte −0,25 / 0; links unten +0,25 / +0,25; rechts unten +0,25 / −0,5 |
| Mittelwert | x −0,25 mm, y −0,05 mm (≈ 0) |
| Größter Versatz | vorher 0,75 mm, mit Korrektur 0,5 mm (Ziel < 1,5 mm erfüllt) |
| Eingetragene Korrektur in `print.yaml` | `versatz_x_mm: -0.25`, `versatz_y_mm: 0` |
| Versatz nach Korrektur (x / y) | siehe 3. Druck |

Beobachtung: x ändert sich von oben (−0,75) nach unten (+0,25) um 1 mm auf 240 mm. Die
Rückseite liegt also leicht gedreht (etwa 0,24°, Papiereinzug). Eine Verschiebung kann das nicht
ausgleichen; es bleibt aber deutlich unter der Toleranz. Weil die Seite verkleinert war, wurde
die Messung mit 100 % wiederholt (3. Druck).

### 2. Druck am 09.12.2026: Kalibrierseite mit Korrektur über die HP-App

Lineal 10–200 mm: 180 mm (94,7 %). Die HP-App am Handy bietet nur „Seite füllen“ und „An Seite
anpassen“, keine 100 %. Der Wert passt zu einer Verkleinerung von A4 auf US-Letter. Ergebnis:
**Nicht über die HP-App drucken.**

### 3. Druck am 09.12.2026: Kalibrierseite mit Korrektur vom PC

| Angabe | Wert |
|---|---|
| Drucker | HP Smart Tank 7000 Series, am PC eingerichtet |
| Papier | Normalpapier 80 g/m² |
| Druckdialog | PDF in Microsoft Edge, Strg+P, Skalierung „Tatsächliche Größe“, beidseitig an der langen Kante |
| Lineal 10–200 mm gemessen | knapp 191 mm (höchstens +0,5 %) |
| Versatz nach Korrektur (x / y) | an allen 5 Messstellen ≈ 0 / ≈ 0 |
| Kartengröße nach dem Schnitt (12.12.2026) | etwa 80,4–80,5 × 120 mm (Soll 80 × 120 ± 0,5 mm) |
| Versatz am Testbogen (12.12.2026) | senkrecht **4–5 mm** (Rückseite höher), waagerecht 0; Ziel < 1,5 mm **nicht** erfüllt |

Die Kalibrierseite zeigte in y überall ≈ 0, der Testbogen 4–5 mm. Gelöst am 21.12.2026, siehe
4. Druck.

Messung am ungeschnittenen Testbogen (Papierkante bis Rahmenlinie, Soll je 31,5 mm):

| | Vorderseite | Rückseite |
|---|---|---|
| oben | 35,5 mm | 29,5 mm |
| unten | 29 mm | 33,5 mm |

Die Vorderseite sitzt also etwa 3 mm zu tief, die Rückseite etwa 2 mm zu hoch.

### 4. Vergleichsdruck und Korrektur am 21.12.2026

| Angabe | Wert |
|---|---|
| Vergleich (Kalibrierseite und Testbogen in einem Druckauftrag) | Kalibrierseite: alle 5 Kreuze x +1 / y −0,25 mm; Testbogen: Rückseite wieder etwa 5 mm höher |
| Folgerung | Versatz reproduzierbar, tritt nur bei vollflächig farbigen Bögen auf; das PDF ist korrekt (nachgemessen) |
| Eingetragene Korrektur in `print.yaml` | `versatz_x_mm: -0.25`, `versatz_y_mm: 5` (am Testbogen ermittelt) |
| Kontrolldruck Testbogen mit Korrektur | Vorder- und Rückseite liegen übereinander, Ziel < 1,5 mm **erfüllt** |

Hinweis: Mit `versatz_y_mm: 5` zeigt die Kalibrierseite mit Korrektur etwa 5 mm Versatz. Das ist
gewollt: Maßgeblich sind die farbigen Kartenbögen, und die verhalten sich wie der Testbogen. Bei
neuem Papier oder Drucker deshalb mit dem Testbogen nachmessen, nicht nur mit der Kalibrierseite.

## Empfohlene Druckeinstellungen (HP Smart Tank 7000 Series)
- Vom PC drucken, nicht über die HP-App am Handy (dort gibt es keine 100 %).
- PDF in Edge öffnen, Strg+P, Drucker HP Smart Tank, Skalierung **„Tatsächliche Größe“**,
  beidseitig, an der langen Seite spiegeln.
- `config/print.yaml`: `versatz_x_mm: -0.25`, `versatz_y_mm: 5` (gemessen auf 80 g/m²).
- Für das finale Papier (z. B. 160 g/m²) Kalibrierseite und Testbogen einmal neu drucken und prüfen; HP
  gibt für automatischen Duplex keine Grenze an, Normalpapier ist mit 60–105 g/m² spezifiziert.
