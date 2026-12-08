# ERRATA — GS++-oscal-app

Chronologisches Fehlerregister nach Knuth-Klassifikation (`algorithm`, `data`, `forgotten`, `mismatch`, `surprise`, `blunder`). Jeder Eintrag benennt Symptom, Ursache, Klasse und den abdeckenden Regressionstest.

## E-004 · ITGS-Ziel-UUID nach Upstream-Schemawechsel nicht aufgelöst

- **Datum:** 2026-12-08
- **Betroffen:** SSP-Generator bis V5.19.1 und Mindeststandard-Werkzeug bis 1.4.2 beim Laden des Mappings ab `685defc`.
- **Behoben in:** Release 5.6, SSP-Generator V5.20.0 und Mindeststandard-Werkzeug 1.5.0.
- **Klasse:** `mismatch`
- **Symptom und Ursache:** Die Resolver lasen nur `oscal_uuid`. Upstream führt die Ziel-UUID jetzt als `alt-identifier`. Der SSP-Index nahm bei fehlender UUID ersatzweise die sprechende ID auf. Beide Werkzeuge lesen jetzt zuerst `alt-identifier`; alte Mappings bleiben lesbar. Fehlende oder nicht auflösbare Zielreferenzen werden übersprungen und protokolliert.
- **Regression:** `tests/repin.test.mjs`, Tests mit Präfix `E-004`.

## E-005 · Mindeststandard-Re-Pin behält alten Mapping-Hash

- **Datum:** 2026-12-08
- **Betroffen:** `mindeststandards/repin.py` vor Release 5.6.
- **Behoben in:** Release 5.6.
- **Klasse:** `forgotten`
- **Symptom und Ursache:** Beim Re-Pin wechselten URL und Resource-UUID des GSMap, der SHA-256 blieb jedoch auf dem alten Stand. Das Skript übernimmt jetzt auch den Mapping-Hash aus dem Werkzeug. Erneutes Ausführen auf dem neuen Pin verändert keine Dateien.
- **Regression:** `Gpp-ai-tool/tests/test_repin.py::test_e005_repin_updates_mapping_hash_and_is_idempotent`.

## E-006 · Quellenprüfung vermischt historische Exporte und aktive Pins

- **Datum:** 2026-12-08
- **Betroffen:** `Gpp-ai-tool/scripts/check_pins.py` bis 1.2.0 beim ersten getrennten Re-Pin.
- **Behoben in:** Release 5.6, Quellenprüfung 1.3.0.
- **Klasse:** `mismatch`
- **Symptom und Ursache:** Die Quellenprüfung wertete Herkunfts-Pins generierter Profile als aktive Quellen. Ein absichtlich beibehaltener Export-Pin erschien dadurch als Widerspruch zum neuen Laufzeit-Pin. Generierte JSON-Artefakte werden jetzt aus dieser Konsistenzprüfung ausgenommen. Die Abdeckungsanalyse übernimmt ihre aktiven ITGS-Pins aus `constants.py`.
- **Regression:** `Gpp-ai-tool/tests/test_repin.py::test_e006_pin_audit_separates_historical_artifacts_but_rejects_active_drift`.

---

## E-001 · Custom Controls ohne eigenen OSCAL Custom Catalog und fehlende Control-Titel

- **Datum:** 2026-04-20
- **Betroffene Versionen:** `ssp_generator.html` ≤ V5.17.1, `ssp_ausfuellen.html` ≤ v1.7.6, `pruefung_ap_ar.html` ≤ build 9.7.4, `abarbeiten_POAM_generator.html` ≤ v2.8, `oscal-schema-validator.html` ≤ 1.11.3
- **Behoben in:** `ssp_generator.html` V5.18.0, `ssp_ausfuellen.html` v1.7.7, `pruefung_ap_ar.html` build 9.7.5, `abarbeiten_POAM_generator.html` v2.9, `oscal-schema-validator.html` 1.11.4, `gpp-agent.js` v1.0.1
- **Klassen:** `mismatch` + `forgotten` + `surprise`
- **Symptom:**
  1. Im `ssp_generator.html` manuell eingegebene neue Control-IDs wurden ohne Titel/Statement direkt in `manualControls` übernommen, landeten im Basis-Katalog-Import (`with-ids` auf den BSI-Grundschutz++-Katalog, in dem sie nicht existieren) sowie als nackte `implemented-requirements` im SSP — ohne eigenen OSCAL Custom Catalog.
  2. Selbst über den Risiko-Dialog angelegte `customControls` erzeugten kein eigenständiges `kind: "catalog"`-Artefakt im Set, fehlten im `back-matter` des SSP, wurden bei `cleanupCustomControls()` gelöscht, sobald ein Risiko editiert/entfernt wurde (selbst wenn KI-Analyse oder Tailoring sie nutzten), und zeigten im Tailoring nur `"Titel nicht im Basis-Katalog"`.
  3. In den Folgewerkzeugen (`ssp_ausfuellen.html`, `pruefung_ap_ar.html`, `abarbeiten_POAM_generator.html`) fehlte bei Custom Controls der Name/Titel, weil `kind: "catalog"`-Artefakte des Sets nicht durchgängig in `catalogControlMap`, `S.catalog` bzw. `P.catalog` indiziert wurden.
  4. Profile mit mehr als einem Import benötigten gemäß Grundregel 9 `merge: { combine: { method: "use-first" }, "as-is": true }`, woran das ungepatchte generierte NIST-OSCAL-1.2.2-JSON-Schema wegen Defekt D37 (`combine` ohne `method`-Property) scheiterte.
- **Ursache:**
  - `mismatch`: `ssp_generator.html` behandelte neue Controls teils als bloße ID-Strings in `manualControls` statt als Einträge eines eigenständigen OSCAL-1.2.2-Custom-Catalogs (`${safeName}_Custom_Catalog.json`, `kind: "catalog"`) mit SHA-256-gepinnter `back-matter`-Referenz in Profil und SSP (Grundregeln 8 & 9).
  - `forgotten`: `adoptDefsFromSet()` in `pruefung_ap_ar.html`, `adoptFromSet()` in `abarbeiten_POAM_generator.html`, `restoreSession()` in `ssp_ausfuellen.html` und `renderTailoredList()` in `ssp_generator.html` lasen Control-Titel nur aus dem BSI-Basiskatalog statt zusätzlich aus den Custom Catalogs des Sets.
  - `surprise`: Das offizielle generierte NIST-JSON-Schema für OSCAL 1.2.2 lässt `combine/@method` bei `additionalProperties: false` aus (bekannter Metaschema-Generator-Bug D37).
- **Regressionstest:** `tests/regression.spec.mjs` — `20 · ERRATA E-001: Custom Controls erzeugen OSCAL-konformen Custom Catalog (SHA-256-gepinnt, 0 Schema-/Regel-Fehler) und behalten ihren Namen in allen Folgewerkzeugen`

---

## E-002 · `PLACEHOLDER`-Mitnahme in `mergeEditorWork()` und `undefined`-Felder in IndexedDB-Artefakten

- **Datum:** 2026-12-06
- **Betroffene Versionen:** `gpp-core.js` ≤ 4.4, `ssp_generator.html` ≤ V5.18.0
- **Behoben in:** `gpp-core.js` 4.5, `ssp_generator.html` V5.19.0
- **Klassen:** `algorithm` + `surprise`
- **Symptom:**
  1. Wurde im `ssp_generator.html` zunächst eine rein methodik-basierte Blaupause gespeichert (die `implemented-requirements: [{ "control-id": "PLACEHOLDER", remarks: "Empty" }]` anlegt) und später ein erstes echtes Control ergänzt, übernahm `mergeEditorWork()` den `PLACEHOLDER`-Eintrag wegen `pr.remarks === "Empty"` dauerhaft in den produktiven SSP (`D5-CONTROL-REF`-Fehler).
  2. Optionale Felder der Form `{ links: undefined, remarks: undefined }` wurden von `JSON.stringify()` beim SHA-256-Hashen verworfen, blieben beim direkten Speichern des Objekts über den IndexedDB-Structured-Clone-Algorithmus aber als eigene Schlüssel mit Wert `undefined` erhalten und lösten bei In-Memory-Schemaprüfungen `Wrong type: expected array, got undefined` aus.
- **Ursache:**
  - `algorithm`: `mergeEditorWork()` prüfte `hatInhalt` auf `pr.remarks`, ohne den eigenen `PLACEHOLDER`-Wächterwert auszunehmen.
  - `surprise`: IndexedDB Structured Clone erhält `{ key: undefined }` als eigene Objekt-Property, während `JSON.stringify()` sie entfernt (`mismatch` zwischen Hash-Text und gespeichertem Objekt).
- **Regressionstest:** `tests/regression.spec.mjs` — `#23 Agent P2: propose_custom_control & propose_ssp_component (Live im ssp_generator + 30s-Sync-Schutz, Kollisions-/Referenzschutz & XSS-Abwehr)`

---

## E-003 · Schwebende Filterleiste (`gppFilterDock`) überdeckt ersten Navigationseintrag im SSP-Generator

- **Datum:** 2026-12-07
- **Betroffene Versionen:** `gpp-core.js` ≤ 4.5, `ssp_generator.html` ≤ V5.19.0
- **Behoben in:** `gpp-core.js` 4.6, `ssp_generator.html` V5.19.1
- **Klassen:** `mismatch` + `forgotten`
- **Symptom:**
  1. Im `ssp_generator.html` schwebte `#gpp-filter-ssp_generator` (`▸ ⌕ CONTROL-FILTER`) mit `position: fixed; left: 14px; top: 96px; z-index: 117` direkt über dem ersten Menüeintrag `1 · Metadaten` in `#sidebar` (und im aufgeklappten Zustand zusätzlich über `2 · KI-Dokumentanalyse` und `3 · Methodik & Assets`).
  2. Das schwebende Element folgte weder der ziehbaren Rail-Breite (`--rail-w`) noch dem Einklappen der Seitenleiste unter `900px` und behielt im hellen Farbschema (`data-theme="light"`) fest codierte Dunkel-Farbwerte.
- **Ursache:**
  - `mismatch`: `gppFilterDock()` hängte das Element pauschal mit `position: fixed` an `document.body` statt im normalen Flex-Fluss in `#sidebar` (analog zu den Filterblöcken in `ssp_ausfuellen.html`, `pruefung_ap_ar.html` und `abarbeiten_POAM_generator.html`) und verwendete fest codierte Slate-Farbwerte aus der Zeit vor `gpp-core.css`.
  - `forgotten`: Eingaben in `#tailoring-search-input`, Quellenwechsel (`selectTailoringSource`) und Agenten-Filteraufrufe (`gppAgentHost.filter` / `navigate`) synchronisierten das Rail-Filterfeld nicht zurück; unter `900px` hätte `navigateToSection('sec-tailoring')` beim Fokussieren des Rail-Suchfelds die Seitenleiste geschlossen.
- **Regressionstest:** `tests/regression.spec.mjs` — `#26 ERRATA E-003: Control-Filter im SSP-Generator sitzt ueberlappungsfrei in der linken Rail, nutzt Theme-Tokens und bleibt bidirektional synchron`


