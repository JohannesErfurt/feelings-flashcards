# Kartendesign (Entscheidungen vom 21.12.2026)

Entwürfe: `output/design/` (`karte_schuechtern.png`, `farbpalette.png`, `logo.png`).
Umgesetzt in `src/feelings_flashcards/render.py` (Maße als Konstanten oben in der Datei),
Farben und Gruppen in `config/emotions/standard_32.yaml`, Logo in `assets/logo.png`.

## Aufbau
- **Rand** (3,5 mm) in der Farbe des Gefühls, auf Vorder- **und** Rückseite. Innen cremefarbene
  Fläche (#FBF7F0) mit runden Ecken.
- **Vorderseite:** Bild oben, darunter das Gefühlswort fett in Braun (#7B5C40).
- **Rückseite:** Logo oben mittig (12 mm breit), Gefühlswort fett in Braun, kurzer Strich in der
  Gefühlsfarbe, allgemeine Erklärung, unten eine Box „ZUM BEISPIEL“ in einer hellen Tönung der
  Gefühlsfarbe (75 % Richtung Weiß) mit dem persönlichen Beispiel.
- **Ecken:** Die Karte selbst hat runde Ecken (Radius 5 mm). Beim Druck bleibt der Bogen
  eckig; die Ecken werden nach dem Zuschneiden mit einem Eckenrunder (5 mm) abgerundet.
- Schrift: Atkinson Hyperlegible.

## Farben
Eine Grundfarbe je Gefühlsgruppe, jedes Gefühl mit eigenem, leicht abweichendem Ton.
Nur für Farbdruck ausgelegt; Unterscheidbarkeit in Graustufen ist nicht gefordert
(Grün und Blau werden grau etwa gleich hell).

| Gruppe | Gefühle und Farben |
|---|---|
| Grundgefühle (Rot) | fröhlich #F7908A, traurig #B83A3A, wütend #E0443E, ängstlich #D46A86, überrascht #F2714E, angeekelt #9E2F35, neugierig #E9798F, mutig #EB5A3C |
| Soziale Gefühle (Grün) | schüchtern #B7D7A8, verlegen #7DB46C, stolz #4F8A4B, einsam #8CC5B0, verliebt #D0E3A0, dankbar #5FA36A, beleidigt #6FB3A0, genervt #A3C46A |
| Zustände (Blau) | müde #A9D4EC, gelangweilt #5C9BD1, aufgeregt #3A6EA5, ruhig #7FC7D9, nervös #B8C7F0, gestresst #4A88C7, verwirrt #8FA9E0, zufrieden #6CB8C9 |
| Komplexere Gefühle (Gelb) | enttäuscht #FFE08A, frustriert #F2B400, eifersüchtig #FFD54F, beschämt #E3A21A, schuldig #FFF0B3, überfordert #F7C948, hoffnungsvoll #EBD25A, erleichtert #F5C46A |
