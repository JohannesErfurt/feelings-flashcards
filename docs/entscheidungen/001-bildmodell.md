# 001 – Bildmodell

**Stand:** 07.12.2026 · **Status:** getroffen (Nutzerentscheidung), Bewertung unvollständig

## Entscheidung

Das Bildmodell für Referenzfiguren und Gefühlsbilder ist **`gemini-nano-banana-2.1`** auf Vertex AI, Region `global`. Es wird über `VERTEX_AI_IMAGE_MODEL` gesetzt.

Imagen wurde **nicht** verglichen. Der Nutzer hat entschieden, nur dieses Modell zu verwenden (Stand 06.12.2026). Die Bewertungsspalte für Imagen bleibt daher leer.

## Grundlage

Spike-Läufe mit 4 Testpersonen (je eine pro Altersstufe), Stile Aquarell, Vektor und 3D, je Person Referenzfigur plus die Gefühle fröhlich, traurig und wütend. Ergebnisse: `output/spike/gemini-nano-banana-2.1/`, Tabellen: `output/spike/ergebnisse_*.csv`.

Die Bewertung ist eine **Sichtung der erzeugten Bilder**, keine Messung. Skala 1 (schlecht) bis 5 (sehr gut).

| Kriterium | Gemini Nano Banana 2.1 | Imagen |
|---|---|---|
| Ähnlichkeit zur Person | 4 | nicht geprüft |
| Konsistenz zwischen Karten | 4 | nicht geprüft |
| Stiltreue | 4 | nicht geprüft |
| Erkennbarkeit des Gefühls | 3 | nicht geprüft |
| Zusammenpassen mehrerer Personen | nicht bewertet | nicht geprüft |
| Kosten | nicht bewertet | nicht geprüft |
| Kinderfotos (je Altersstufe) | siehe unten | nicht geprüft |

### Erläuterungen

- **Ähnlichkeit:** Frisur, Kleidung und Merkmale wie Brille und Bart sind auf den Bildern wiedererkennbar.
- **Konsistenz:** Kleidung und Frisur bleiben über die Gefühle gleich.
- **Stiltreue:** Aquarell, Vektor und 3D sind jeweils klar als der gewählte Stil erkennbar.
- **Erkennbarkeit:** Fröhlich und traurig sind gut lesbar. Wütend ist vor allem bei Erwachsenen und Jugendlichen eher dezent (zusammengebissene Zähne, Fäuste). Die Körperhaltung trägt das Gefühl nur teilweise.
- **Zusammenpassen mehrerer Personen:** Der Zwei-Personen-Lauf ist nicht abgeschlossen (Quota-Limit), daher keine Bewertung.
- **Kosten:** Die API liefert keine Kosten. Gemessen wurde nur die Dauer: rund 12 bis 27 Sekunden pro Bild. Zusätzlich ist das Quota-Limit ein Betriebsrisiko: Bei Läufen ohne Pause kamen viele Anfragen mit `429 RESOURCE_EXHAUSTED`. Mit 60 s Pause zwischen Bildern lief es besser, war aber nicht fehlerfrei.

### Verhalten bei Kinderfotos

| Altersstufe | Person | Aquarell/Vektor | 3D | Bewertung |
|---|---|---|---|---|
| kita (2–5) | Elias, 4 | ok | ok | 4 |
| grundschule (6–10) | Leonie, 7 (echtes Foto) | ok | **Referenz blockiert** | 3 |
| grundschule (6–10) | KI-generiertes Kind, 7 | ok | ok, **„wütend“ blockiert** | 3 |
| jugendliche (11–15) | KI-generiert, 13 | ok | ok | 4 |
| erwachsene (ab 16) | Johannes, 38 | ok | ok | 4 |

**Blockaden:** Alle blockierten Anfragen lieferten `IMAGE_PROHIBITED_CONTENT` mit dem Hinweis auf „Interessen von Drittanbietern von Inhalten“ (Support-Code 35561575). Sie treten nur im 3D-Stil auf, bei einem echten Kinderfoto und bei einem Gefühl. Keine Blockade im Aquarell- oder Vektor-Stil.

## Offene Punkte

- **Google-Feedback** zur Blockade (Support-Code 35561575) ist beim Nutzer, noch nicht eingereicht.
- **3D-Stil bei Kindern:** nicht abschließend geklärt. Ob der Prompt oder der Stil die Blockade auslöst, ist nicht belegt.
- **Zwei-Personen-Lauf:** nicht abgeschlossen.
- **Nur ein Modell geprüft:** Der Plan verlangt den Vergleich beider Modelle. Der Nutzer hat Imagen aus der Auswahl genommen. Falls Imagen später doch geprüft werden soll, wird dieses Dokument ergänzt.
- **Kosten** sind nicht ermittelt. Die API liefert keine Preisangabe, und die Abrechnung liegt bei Google.

## Nächster Schritt bei Blockaden

Falls die Blockade im 3D-Stil bei Kinderfotos nicht als Fehler anerkannt wird, ist der 3D-Stil für Kinderfotos mit diesem Modell nicht nutzbar. Dann bleiben Aquarell und Vektor. Eine Freischaltung der Kinder-Darstellung bei Google ist nach dem Plan (Abschnitt 9) der nächste Schritt.
