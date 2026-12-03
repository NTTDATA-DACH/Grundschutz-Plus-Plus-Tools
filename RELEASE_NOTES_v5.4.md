# Grundschutz++ OSCAL Tools – Version 5.4 (Mappings zu ISO 27001/27002, C5:2026 und NIS2)

Version 5.4 beantwortet eine praktische Frage: Wie hängen die Controls des Grundschutz++-Anwenderkatalogs mit anderen Standards zusammen? Dazu kommen drei neue Mapping-Dateien, ein neuer OSCAL-Katalog für die NIS2-Durchführungsverordnung und eine gemeinsame Mapping-Anzeige in den Browser-Werkzeugen. Die Pipeline arbeitet jetzt mit Gemini 4.

**Die Mappings sind eine Orientierungshilfe, kein geprüfter Konformitätsnachweis.** Sie wurden von einem Sprachmodell erzeugt und von demselben Modell in einem zweiten Schritt geprüft, nicht von Fachleuten. Wer daraus eine Aussage gegenüber Prüfern ableitet, liest die Begründung des jeweiligen Paars und entscheidet selbst.

## Neue Mapping-Dateien (`hilfsdateien/`)

| Datei | Zielstandard | Paare (streng + teilweise) | GS++-Controls mit Mapping | Ziel-Einheiten mit Mapping |
|---|---|---|---|---|
| `gpp_iso27001_2022_mapping.json` | ISO/IEC 27001:2022 Klauseln 4–10 und Annex A (= ISO/IEC 27002:2022) | 1.965 (816 + 1.149) | 969 von 1001 | 123 von 123 |
| `gpp_c5_2026_mapping.json` | BSI C5:2026, Basis- und Zusatzkriterien | 1.044 (826 + 218) | 559 von 1001 | 406 von 623 |
| `gpp_enisa_nis2_mapping.json` | Anhang der DVO (EU) 2024/2690 (NIS2) | 871 (583 + 288) | 576 von 1001 | 149 von 161 |

990 der 1001 GS++-Controls haben damit mindestens eine Zuordnung: 382 zu allen drei Standards, 350 zu zweien, 258 zu einem.

Alle drei sind OSCAL-1.2.2-Mapping-Collections und gegen das Schema geprüft. Jeder Eintrag trägt:

- die Relation des GS++-Controls zum Ziel (`equivalent-to`, `subset-of`, `superset-of`, `intersects-with`),
- eine kurze deutsche Begründung in `remarks`,
- `matching-direction`: von welcher Seite die Suche das Paar gefunden hat (`beide`, `gpp-seitig`, selten `ziel-seitig`),
- `check-status`: `bestaetigt` (strenge Prüfung: derselbe Regelungsgegenstand) oder `teilweise` (weiche Prüfung: Teilüberdeckung).

### Wie die Mappings entstanden sind

1. **Kandidatensuche von beiden Seiten.** Das Modell sucht zu jedem GS++-Control passende Ziel-Kriterien und zu jedem Ziel-Kriterium passende GS++-Controls. IDs, die es nicht gibt, werden verworfen.
2. **Schnellprüfung.** Jeder Kandidat wird mit eigenem Prüfauftrag noch einmal beurteilt; nur bestätigte Paare werden veröffentlicht. Dabei wird auch die Relation bestimmt. Die Prüfung verwirft gut die Hälfte der Kandidaten.

Kandidaten, die nur von der Zielseite aus gefunden wurden, sind nicht enthalten, außer das strengere Prüfmodell hatte sie bestätigt. Ein strengeres Prüfmodell hatte in einer Stichprobe von rund 1.100 Paaren etwa 70 % der beidseitig gefundenen, 30 % der nur GS++-seitig und 10 % der nur zielseitig gefundenen Paare bestätigt. Die Urteile dieser Stichprobe sind übernommen: Was dort abgelehnt wurde, fehlt; was dort bestätigt wurde, ist enthalten.

3. **Weicher zweiter Durchgang für Teilüberdeckungen.** Die strenge Prüfung ließ viele Controls ohne Zuordnung, weil ein konkretes GS++-Control und ein allgemeiner formuliertes Ziel-Kriterium selten denselben Umfang haben. Der zweite Durchgang bestätigt ein Paar, wenn die Umsetzung des GS++-Controls einen benennbaren Teil des Ziel-Kriteriums erfüllt oder umgekehrt; bloßes Unterstützen oder Vorbereiten genügt nicht. Bei ISO lief er über alle Controls, bei C5 und NIS2 über die 256 Controls, die nach der strengen Prüfung weder ein ISO- noch ein NIS2-Mapping hatten. Diese Einträge tragen `check-status = teilweise` und sind meist `subset-of`: Das GS++-Control ist die engere Einzelmaßnahme.

Wer nur die belastbareren Zuordnungen will, filtert auf `check-status = bestaetigt`.

Ein GS++-Control ohne Eintrag bedeutet also nicht, dass es im Zielstandard keine Entsprechung gibt, sondern nur, dass kein Paar die Prüfung bestanden hat.

### ISO/IEC 27001 und 27002

Die ISO-Normen sind urheberrechtlich geschützt; ihr Wortlaut steht nicht im Repository und nicht in der Mapping-Datei. Verglichen wurde gegen eigene deutsche Kurzbeschreibungen der 30 Unterklauseln und 93 Controls (`Gpp-ai-tool/src/utils/iso27001_2022_beschreibungen.py`), die aus Fachwissen formuliert sind. Die ID-Liste ist mit den ISO-Referenzen der ENISA-Mapping-Tabelle abgeglichen. Annex-A-Controls tragen immer das Präfix `A.` (`A.5.1`), weil `5.1` auch eine Klausel der ISO/IEC 27001 ist; `A.5.1` entspricht Control 5.1 der ISO/IEC 27002:2022.

Wer eine lizenzierte Kopie der Normen hat, kann sie lokal einlesen (`scripts/prepare_iso27001_local_corpus.py`) und das Mapping gegen den Normtext neu erzeugen. Die Datei bleibt lokal und ist gitignored.

## Neuer Katalog (`kataloge/`)

`enisa-nis2-2024-2690-oscal-catalog.json` enthält den Anhang der Durchführungsverordnung (EU) 2024/2690 als OSCAL-Katalog: 13 Kapitel, 53 Abschnitte, 161 Einheiten. Jede Einheit trägt den amtlichen deutschen Verordnungstext, die ENISA Technical Implementation Guidance (v1.0) und die Querverweise der ENISA-Mapping-Tabelle (v1.2) auf ISO/IEC 27001 und NIST CSF 2.0. Der Katalog wird deterministisch aus den drei Quellen gebaut (`scripts/build_enisa_nis2_catalog.py`), die per SHA-256 gepinnt sind.

## Browser-Anwendungen (`GS++-oscal-app/`)

- **Eine Mapping-Logik statt vier Kopien.** `gppMappings` in `gpp-core.js` lädt und zeigt die Mappings zu Edition 2023, ISO 27001/27002, C5:2026 und NIS2 für GS++ Explorer, SSP-Generator, SSP ausfüllen und Prüfung AP/AR.
- **Pill-Leiste je Control.** Jedes Control zeigt, zu welchen Standards es Zuordnungen hat; ein Klick öffnet die Tabelle mit Ziel, Relation und Begründung.
- **Filter und Rückwärtssuche im Explorer.** Controls lassen sich nach Standard filtern und über eine Ziel-ID finden (z. B. alle GS++-Controls zu `A.8.13`).
- **Fehlende Dateien stören nicht.** Ist eine Mapping-Datei nicht erreichbar, bleibt die Anwendung benutzbar; der Standard wird als nicht verfügbar angezeigt.
- Der NIS2-Katalog ist im Explorer als Katalogquelle wählbar.

## Python-Pipeline (`Gpp-ai-tool/`)

- **Gemini 4, zwei Rollen.** `GEMINI_MODEL=gemini-4-hydrogen` erzeugt, `GEMINI_JUDGE_MODEL=gemini-4-neon` prüft. Am Ende jedes Laufs steht je Modell ein Bericht mit Calls, Tokens, Cache-Trefferquote und Kosten in USD.
- **Neue Stage `stage_standard_mapping`** mit `--target {iso27001,c5,enisa-nis2,all}`. Jeder Call wird als Zeile gesichert; ein abgebrochener Lauf setzt ohne doppelte Calls fort.
- **Prüftiefe wählbar: `--check {full,quick,none}`.**
  - `full`: Prüfung und Relationsbestimmung durch das Judge-Modell. Etwa 60–140 USD je Zielstandard.
  - `quick`: ein günstiger Call für Urteil und Relation. Etwa 0,3 Cent je Paar; die drei veröffentlichten Dateien haben in diesem Schritt zusammen 10,82 USD gekostet.
  - `--soft all|DATEI` (zusammen mit `quick`): weicher zweiter Durchgang für Teilüberdeckungen, 7,56 USD für alle drei Dateien.
  - `none`: Kandidaten ohne Prüfung, Relation pauschal `intersects-with`, `check-status=ungeprueft`.
- **Implizites Caching nur in der Region `eu`.** Auf `global` gab es in den Messungen keine Cache-Treffer; die Läufe verwenden `REGION=eu`.
- `check_pins.py` 1.2.0 prüft auch die Pins auf Dateien des eigenen Repositories und die SHA-256 der Zielkataloge.

## Versionen der Anwendungen

| Anwendung | Version |
|---|---|
| gemeinsamer Kern (gpp-core.js) | 4.3 · Cache-Buster v4.3 |
| GS++ Explorer (GSpp-Viewer) | v9.13 · Mapping-Filter, Rückwärtssuche, NIS2-Katalog |
| SSP-Generator / Editor (ssp_generator) | V5.18.4 · Mapping-Leiste |
| SSP ausfüllen / Grundschutzcheck (ssp_ausfuellen) | v1.7.5 · Mapping-Leiste |
| Prüfung AP/AR (pruefung_ap_ar) | build 9.7.3 · Mapping-Leiste |
| Pipeline (Gpp-ai-tool) | 5.4.0 · Gemini 4, `stage_standard_mapping` |

Die übrigen Anwendungen sind bis auf den Kern-Cache-Buster unverändert.

## Kompatibilitäts- und Migrationshinweise

- **Einmal mit Strg+F5 laden.** `gpp-core.js` trägt den Cache-Buster `v=4.3`.
- **Pins.** Der Katalog-Pin der BSI-Bibliothek (`dc44ea4f`) ist unverändert. Die drei Mapping-Dateien werden am Tools-Commit `cc6ada4` geladen, der NIS2-Katalog an `8f53b42`; alle übrigen eigenen Quellen bleiben bei `1880842`.
- **Pipeline-Umgebung.** `google-genai` ist auf `>=2.34.0,<4` gepinnt. Wer die Pipeline selbst betreibt, setzt `GEMINI_MODEL` und `GEMINI_JUDGE_MODEL` oder übernimmt die Standardwerte.
- **Das unvollständige Annex-A-Mapping der BSI-Bibliothek** wird nicht geladen und nicht angezeigt; maßgeblich ist allein die eigene Datei.
- **Auslieferung:** `GS++-oscal-app/GS++-oscal-app.zip` enthält die zwölf Distributionsdateien dieses Stands.

## Bekannte Grenzen

- Im C5-Katalog haben sechs Einträge (`gc-undefined`) keine eigene ID und keinen Text; sie sind keine Mapping-Ziele.
- 11 GS++-Controls haben zu keinem der drei Standards eine Zuordnung; 12 NIS2-Punkte und 217 C5-Kriterien haben kein Paar.
- Bei C5 und NIS2 lief der weiche Durchgang nur über 256 Controls. Für die übrigen Controls sind dort nur streng bestätigte Paare enthalten.
- Prüfer und Erzeuger sind bei `--check quick` dasselbe Modell mit unterschiedlichem Auftrag. Das ist schwächer als eine unabhängige Prüfung.
- `check_pins.py` meldet weiterhin eine uneinheitliche Pin-Angabe für das BSI-Mapping IT-Grundschutz 2023 → GS++ (`dc44ea4` in der Oberfläche, `8f0bcd1` in der Pipeline; Bytes identisch). Das bestand schon vor 5.4.
