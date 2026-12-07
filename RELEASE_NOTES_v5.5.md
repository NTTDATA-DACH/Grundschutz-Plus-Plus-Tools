# Grundschutz++ OSCAL Tools – Version 5.5 (Katalogarbeit-Assistent, Artefakt-Werkzeuge, Gemini 4 und Custom Catalogs)

Wer mit Grundschutz++ in OSCAL arbeitet, wechselt bisher ständig zwischen Katalog-JSON, BSI-Standard 300-1, Handbuch und fünf getrennten Browser-Werkzeugen. Version 5.5 zieht diese Arbeit in einer gemeinsamen Seitenleiste direkt im Browser zusammen, stellt die KI-Schicht auf Gemini 4 um, lagert die OSCAL-1.2.2-Validierung in eine geteilte Bibliothek aus und speichert organisationseigene Controls durchgängig in einem eigenen OSCAL Custom Catalog. Außerdem veröffentlicht ein neuer Workflow die statischen Werkzeuge direkt über GitHub Pages.

Da Version 5.4 (`RELEASE_NOTES_v5.4.md`, Multi-Standard-Mappings zu ISO/IEC 27001/27002, BSI C5:2026 und ENISA NIS2) ohne eigenen Git-Tag auf `main` lag, enthält das GitHub-Release `v5.5` gegenüber `v5.3` auch sämtliche Mapping- und Pipeline-Erweiterungen aus 5.4.

**Antworten und Änderungsvorschläge des Assistenten sind Arbeitsentwürfe.** Der deterministische Prüfkern verifiziert Control-IDs, wörtliche Zitate, Modalverben und das OSCAL-1.2.2-Schema in JavaScript; die fachliche Angemessenheit für den konkreten Informationsverbund beurteilt weiterhin der Bearbeiter oder Prüfer vor dem Übernehmen.

## Katalogarbeit-Assistent im Browser (`gpp-agent.js` 1.1.0)

Über den Schalter `◈ ASSISTENT` in der Kopfzeile von `index.html` (`Strg+Umschalt+K`) oder den schwebenden Knopf im Einzelbetrieb öffnet sich rechts neben dem aktiven Werkzeug der Assistent. Er kommt ohne eigenes Backend aus und nutzt den in `config.html` hinterlegten KI-Endpunkt (Gemini über native `functionDeclarations` mit Erhalt der `thoughtSignature`, OpenRouter und eigene OpenAI-kompatible Dienste über `tools` samt ReAct-Fallback).

- **Deterministische Vorab-Auflösung und Ausgangsprüfung.** Reine Nachschlagebefehle wie `/stats`, `/stats GC`, `/verify <Text>` oder eine einzelne Control-ID (`GC.1.1`) beantwortet der Browser lokal in JavaScript mit 0 Modellaufrufen. Bei Modellläufen durchläuft jede Antwort vor der Anzeige einen JavaScript-Port von `verify_kapitel.py`: Er prüft alle genannten Control-IDs gegen den SHA-256-gepinnten Anwenderkatalog und die Custom Catalogs des aktiven Sets, vergleicht Blockzitate nach `{{Label}}`-Substitution wortgleich mit dem `statement`-Text, kontrolliert Modalverben sowie `documentation`-Props in Tabellen und fängt Stilverstöße ab. Meldet die Prüfung einen Befund, startet automatisch höchstens eine Korrekturrunde.
- **BSI-Standard 300-1 als Referenzbestand.** Der Assistent kennt die fünf Prozessschritte, die 35 Mindestkriterien der Risikobetrachtung (Anhang 3) und die 15 dokumentierten Übergangsstellen zwischen BSI-Standard 300-1 (Version 1.0 vom 20.10.2026) und dem aktuellen Katalog-Build (`dc44ea4f`), etwa beim dreiwertigen Umsetzungsstatus (`UMS.1.1`) oder den kategorielosen Anforderungen (`STM.2.1.5`).
- **22 Werkzeuge in drei Klassen:**
  - *Lesen, Prüfen und Verfolgen (10 Werkzeuge, sofortige Ausführung):* `catalog_overview`, `get_control` (inklusive Mappings zu ED23, ISO 27001, C5:2026 und NIS2), `search_catalog`, `check_standard_300_1`, `get_workspace_context` (optional mit reiner Metadaten-Übersicht aller lokalen Sets), `inspect_artefact` (für `catalog`, `component`, `profile`, `ssp`, `ap`, `ar`, `poam`, `report`), `validate_artefact`, `trace_control` (Durchstich-Matrix Katalog → Profil → SSP → AP → AR → POA&M samt Lückenerkennung), `verify_markdown` und `read_handbuch_chapter`.
  - *Oberflächensteuerung (2 Werkzeuge):* `ui_navigate` und `ui_filter` steuern das eingebettete oder einzeln geöffnete Werkzeug über eine `postMessage`-Brücke mit Sitzungs-Token (`gppAgentHost`), auch unter `file://`.
  - *Änderungsvorschläge mit Pflichtfreigabe (10 Werkzeuge):* `propose_ssp_implementation`, `propose_ssp_component`, `propose_custom_control`, `propose_profile_alter`, `propose_assessment_finding`, `propose_poam_item`, `propose_markdown_report`, `propose_artefact_init`, `propose_artefact_manage` und `propose_batch`.
- **Zwei-Phasen-Freigabe, Multi-CAS und All-or-Nothing-Batches.** Kein Modellaufruf verändert direkt die IndexedDB. Jeder Vorschlag validiert Eingaben, Referenzen und das OSCAL-1.2.2-Schema vorab im Arbeitsspeicher und zeigt im Chat eine Vorher-Nachher-Karte. Erst ein echter Mausklick (`event.isTrusted === true`) vergleicht per Compare-and-Swap die `sha256`-Prüfsummen aller berührten Artefakte und zugehörigen Werkzeug-Workspaces, prüft die Set-Sperre (`gppRemote.requireLock`) und schreibt entweder über den Live-Adapter des gerade geöffneten Werkzeugs oder in den Set-Speicher.
- **Geschützter Lebenszyklus und atomare Pakete.** `propose_artefact_init` erzeugt fehlende Glieder der OSCAL-Kette (`profile` → `ssp` → `ap` → `ar` → `poam`) mit SHA-256-gepinnten `back-matter`-Importen und bricht ab, sobald ein Singleton bereits existiert. `propose_artefact_manage` benennt Artefakte um (inklusive Nachziehen relativer `rlink`-Dateinamen in Schwesterdateien), kopiert sie mit frischer Wurzel-UUID oder löscht sie hinter einer rot markierten Warnkarte: Vor dem Löschen blockiert eine Referenzprüfung verwaiste Verweise im Set, entlädt bei Bedarf den offenen Werkzeug-Frame gegen `pagehide`-Autosaves und entfernt zugehörige `workspace`-Datensätze mit. `propose_batch` bündelt bis zu acht Einzelschritte und bricht vor dem ersten Schreibvorgang komplett ab, falls ein Schritt oder eine Schema-Prüfung scheitert.

## Gemeinsame OSCAL-1.2.2-Validierungsbibliothek (`gpp-oscal-validate.js` 1.0.0)

Die sieben eingebetteten OSCAL-1.2.2-JSON-Schemas (~570 KB), der Patch für den bekannten NIST-Metaschema-Generator-Defekt D37 (`profile.merge.combine.method`), die mechanischen Regeln `D1` bis `D9` und die Set-weite Referenz- und Hash-Prüfung (`checkCrossSetIntegrity`) wurden aus `oscal-schema-validator.html` in `gpp-oscal-validate.js` ausgelagert.

- `oscal-schema-validator.html` (1.11.5) bindet die Bibliothek direkt ein und schrumpft dadurch von rund 765 KB auf 183 KB.
- Alle übrigen Seiten laden die 570 KB beim Start überhaupt nicht; der Assistent zieht die Datei erst beim ersten Validierungs- oder Schreibaufruf über `gppLoadLib("gpp-oscal-validate.js")` nach (`GPP_LOCAL_LIBS` ohne `crossOrigin="anonymous"`, daher auch unter `file://` lauffähig).
- Die Hash-Prüfung auf Schwesterdateien erkennt sowohl den regulären Artefakt-SHA-256 als auch die UTF-8-BOM-Serialisierung (`\uFEFF`), mit der `ssp_generator.html` das zugehörige Blaupausen-Profil im SSP pinnt.

## OSCAL Custom Catalogs und Katalogauswahl im Explorer

- **Eigene Controls im Custom Catalog (`ssp_generator.html` V5.19.1, `ERRATA E-001`).** Neue Controls, die über den Anwenderkatalog hinausgehen, werden als eigenständiger OSCAL-1.2.2-Katalog (`*_Custom_Catalog.json`, `kind: "catalog"`) mit `groups`, `title`, `statement`, optionaler `guidance`, `modal_verb` und stabiler `alt-identifier`-UUID im Set abgelegt. Profil und SSP referenzieren ihn über eine SHA-256-gepinnte `back-matter`-Resource samt `base64`-Einbettung; Profile mit mehreren Importen setzen verbindlich `merge: { combine: { method: "use-first" }, "as-is": true }` (Grundregeln 8 und 9). Manuell im Tailoring eingegebene unbekannte IDs öffnen direkt den Custom-Catalog-Dialog, Kollisionen mit bestehenden BSI-Katalog-IDs werden abgewiesen, und alle Folgewerkzeuge (`ssp_ausfuellen.html` v1.7.8, `pruefung_ap_ar.html` build 9.7.5, `abarbeiten_POAM_generator.html` v2.9) lösen Titel und Anforderungstexte aus den Custom Catalogs des Sets auf.
- **Set-Kataloge im Explorer (`GSpp-Viewer.html` v9.15).** Eigene Custom Catalogs und in ein Set hochgeladene externe OSCAL-Kataloge erscheinen im Abschnitt „Katalog hinzufügen" in einer eigenen Schnellauswahl und lassen sich direkt aus dem aktiven Set laden.
- **Fehlerregister (`GS++-oscal-app/ERRATA.md`).** Bestätigte Fehler werden mit Ursache, Knuth-Klasse und zugehörigem Playwright-Regressionstest protokolliert (`E-001`: Custom Catalogs und D37; `E-002`: Ausschluss des initialen `PLACEHOLDER`-Wächters in `mergeEditorWork` sowie JSON-Normalisierung in `gppArtefacts.save()` gegen `undefined`-Felder beim IndexedDB Structured Clone; `E-003`: Einbettung von `gppFilterDock` im normalen Flex-Fluss der linken Rail statt als überdeckendes `position: fixed`-Overlay über `1 · Metadaten` im SSP-Generator).

## Gemini 4, Long Decode und Caching (`gpp-core.js` 4.6, `config.html`)

- **Aktuelle Gemini-4-Modelle.** `config.html` und `gpp-core.js` führen `gemini-4-hydrogen` als Standardmodell, `gemini-4-neon` für Prüfaufgaben, `gemini-4-carbon` sowie `gemini-3.8-flash`, `gemini-3.6-flash` und `gemini-3.5-flash-lite`. Veraltete Modellkennungen (`gemini-4-argon`, `gemini-3.5-flash`) und das von Gemini 4 mit HTTP 400 abgelehnte `thinkingLevel = "minimal"` sind entfernt; `xhigh` steht auf Hydrogen und Neon bereit und wird auf Carbon sowie 3.x automatisch auf `high` begrenzt. Sampling-Parameter werden auf Gemini 4 weggelassen.
- **Ausgaben bis 1.000.000 Tokens.** Überschreitet `ai:maxoutput` ein 64K-Segment, setzt `_geminiRunHops` die Antwort über `continuationToken` automatisch fort (20 Minuten Timeout je Segment, Herausfiltern interner `thought`-Parts).
- **Warm-then-Fan-out für implizites Prefix-Caching.** `gppAi.pool()` verarbeitet bei mehreren Elementen zuerst Element 0 allein und öffnet erst danach die parallelen Worker, damit der gemeinsame Prompt-Präfix ab 4.096 Tokens mit 95 Prozent Rabatt aus dem impliziten Cache bedient wird.

## Versionen der Anwendungen

| Anwendung | Version |
|---|---|
| gemeinsamer Kern (`gpp-core.js`) | 4.6 · Cache-Buster `v=4.6` |
| Katalogarbeit-Assistent (`gpp-agent.js`) | 1.1.0 · 22 Werkzeuge, `verify_kapitel`-Port, Multi-CAS & Batch |
| OSCAL-Validierungsbibliothek (`gpp-oscal-validate.js`) | 1.0.0 · OSCAL 1.2.2 Schemas, Regeln `D1`–`D9`, Cross-Set-Prüfung |
| Übersicht (`index.html`) | 1.10 · Assistenten-Leiste, Frame-Navigation |
| GS++ Explorer (`GSpp-Viewer.html`) | v9.15 · Schnellauswahl für Kataloge aus dem aktiven Set |
| BSI → G++ Profil (`Baustein_2_Profile.html`) | 0.12.4 · Live-Adapter für Profil- und Custom-Control-Vorschläge |
| SSP-Generator / Editor (`ssp_generator.html`) | V5.19.1 · OSCAL Custom Catalog, Live-Adapter, `ERRATA E-001`–`E-003` |
| SSP ausfüllen / Grundschutzcheck (`ssp_ausfuellen.html`) | v1.7.8 · Custom-Catalog-Index, Komponenten-Live-Adapter |
| Prüfung AP/AR (`pruefung_ap_ar.html`) | build 9.7.5 · Custom-Catalog-Index, Live-Adapter |
| POA&M-Generator (`abarbeiten_POAM_generator.html`) | v2.9 · Custom-Catalog-Index, Live-Adapter & Upsert |
| OSCAL Schema Validator (`oscal-schema-validator.html`) | 1.11.5 · Anbindung an `gpp-oscal-validate.js`, D37-Patch |
| Pipeline (`Gpp-ai-tool`) | 5.4.0 (unverändert seit 5.4) |

## Kompatibilitäts- und Migrationshinweise

- **Einmal mit Strg+F5 neu laden.** Alle HTML-Dateien referenzieren `gpp-core.js?v=4.6` und `gpp-core.css?v=4.6`.
- **Gemini-Modelleinstellungen.** Alte gespeicherte Werte wie `gemini-3.5-flash`, `gemini-4-argon` oder `thinking = minimal` im Browser-Speicher migriert `gpp-core.js` beim Lesen automatisch auf `gemini-4-hydrogen` und `medium` bzw. `low`.
- **Bestehende Custom Controls in älteren Blaupausen.** `ssp_generator.html` liest sowohl eingebettete Kataloge aus `back-matter` als auch Altbestände mit `modify.inserts` ein und überführt sie beim nächsten Speichern in das neue gepinnte `*_Custom_Catalog.json`-Format.
- **Unveränderte Quellen-Pins.** Der BSI-Katalog-Pin (`dc44ea4f`, SHA-256 `9497c7a9…`), der Mapping-Selbst-Pin (`cc6ada4`), der NIS2-Katalog-Pin (`8f53b42`) und der Profil-Selbst-Pin (`1880842`) gelten unverändert weiter.
- **Auslieferung und Tests.** `GS++-oscal-app/GS++-oscal-app.zip` enthält jetzt 15 flach gepackte Distributionsdateien (neu gegenüber 5.4: `gpp-agent.js`, `gpp-oscal-validate.js` und `ERRATA.md`). Die Offline-Playwright-Suite umfasst 22 End-to-End-Tests (`#1` bis `#26`).

## Bekannte Grenzen

- Öffnet ein Nutzer ein einzelnes Werkzeug direkt über `file://` ohne lokalen Webserver, blockieren manche Browser je nach Sicherheitseinstellung direkte `fetch()`-Aufrufe an externe KI-APIs wegen CORS; alle deterministischen Funktionen (`/stats`, `/verify`, Katalogsuche, Schema-Validierung) arbeiten davon unabhängig lokal weiter.
- Bei OpenAI-kompatiblen lokalen Endpunkten ohne native Tool-Calling-Unterstützung wechselt `gppAi.chatWithTools` auf einen JSON-ReAct-Fallback; dessen Treffsicherheit bei verschachtelten `propose_batch`-Aufrufen hängt stark vom verwendeten lokalen Modell ab.
- Die aus Version 5.4 bekannten Grenzen der KI-generierten Standard-Mappings (siehe `RELEASE_NOTES_v5.4.md`) gelten unverändert, da die Mapping-Dateien in 5.5 identisch geblieben sind.
