# ERRATA — GS++-oscal-app

Chronologisches Fehlerregister nach Knuth-Klassifikation (`algorithm`, `data`, `forgotten`, `mismatch`, `surprise`, `blunder`). Jeder Eintrag benennt Symptom, Ursache, Klasse und den abdeckenden Regressionstest in `GS++-oscal-app/tests/regression.spec.mjs`.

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

---

## E-004 · Katalogarbeit-Agent kennt keine Zielobjekt-Profile an SSP-Komponenten, erfindet lose Mini-Profile und `set://<id>`-Komponentenlinks scheitern in Folgewerkzeugen

- **Datum:** 2026-12-08
- **Betroffene Versionen:** `gpp-agent.js` ≤ 1.1.0, `ssp_generator.html` ≤ V5.19.1, `ssp_ausfuellen.html` ≤ v1.7.8, `pruefung_ap_ar.html` ≤ build 9.7.5
- **Behoben in:** `gpp-agent.js` 1.2.0, `ssp_generator.html` V5.19.2, `ssp_ausfuellen.html` v1.7.9, `pruefung_ap_ar.html` build 9.7.6
- **Klassen:** `forgotten` + `mismatch`
- **Symptom:**
  1. Sollte der Assistent ein konkretes Zielobjekt (z. B. einen physischen Linux-Server `joerg`) samt Hostsystem-Profil im SSP anlegen, legte er die Komponente nackt ohne Profil-Link (`ohneKategorie: true`, `controls: 0`, ohne `sicherheitsniveau`) an, riet freihändig 14 Controls in ein unverbundenes Einzelprofil (`propose_artefact_init(kind='profile')`) und behauptete anschließend, in OSCAL 1.2.2 könne eine SSP-Komponente kein Profil nutzen — bis hin zum Vorschlag, den bestehenden Blaupausen-SSP zu löschen.
  2. Selbst bei bereits vorhandenen profilgebundenen Komponenten waren `links[rel="profile"]`, `zielobjektkategorie` und `sicherheitsniveau` weder in `inspect_artefact(kind="ssp")` noch im `getSnapshot()` des `ssp_generator.html` für den Agenten sichtbar.
  3. Wurde im `ssp_generator.html` einer Komponente ein Profil aus dem aktiven Arbeitsstand zugewiesen (`links: [{ href: "set://<id>", rel: "profile" }]`), konnten `ssp_ausfuellen.html` und `pruefung_ap_ar.html` das `set://`-Schema nicht auflösen und luden für diese Komponente 0 Soll-Controls; zudem meldete `validate_artefact` auf frisch modellierten Blaupausen den Generator-Platzhalter `"PLACEHOLDER"` fälschlich als `D5-CONTROL-REF`-Fehler.
- **Ursache:**
  - `forgotten`: Dem Agenten fehlten sowohl die System-Prompt-Regel für das Zwei-Ebenen-Modell der Werkzeugsammlung (Systemebene: `import-profile` auf das aggregierte Blaupausen-Profil; Komponentenebene: `links[rel="profile"]` + Props `zielobjektkategorie` / `sicherheitsniveau`) als auch ein deterministisches Suchwerkzeug (`list_target_profiles`) über die 39 gepinnten G++-Zielobjektkategorie-Profile, die 97 ED23-Baustein-Profile und die Set-Profile.
  - `mismatch`: `propose_ssp_component` (`gpp-agent.js` & `ssp_generator.html`) kannte weder `profile_source` noch `sec_level`, schrieb im Live-Generator hart `ohneKategorie: true` ohne Übernahme der Profil-Controls in `Blaupause_Profile.json` und ohne Nachziehen des UTF-8-BOM-SHA-256-Pins; in `ssp_ausfuellen.html` und `pruefung_ap_ar.html` wurden Set-Profile nur unter `r.filename`, nicht unter `set://${r.id}` registriert.
- **Regressionstest:** `tests/regression.spec.mjs` — `#27 ERRATA E-004: list_target_profiles, profilgebundene SSP-Komponenten (hostsysteme + set://<id>) live & offline samt Folgewerkzeug-Aufloesung`

---

## E-005 · Massen-/Testbefüllung einer SSP-Komponente stoppt bei 8 Controls (`pagehide`-Autosave-Rennen) und linke Seitenleiste in `ssp_ausfuellen.html` scrollt nicht

- **Datum:** 2026-12-09
- **Betroffene Versionen:** `gpp-agent.js` ≤ 1.2.0, `ssp_ausfuellen.html` ≤ v1.7.9, `pruefung_ap_ar.html` ≤ build 9.7.6
- **Behoben in:** `gpp-agent.js` 1.2.1, `ssp_ausfuellen.html` v1.7.10, `pruefung_ap_ar.html` build 9.7.7
- **Klassen:** `forgotten` + `mismatch`
- **Symptom:**
  1. Beim Auftrag, alle Controls eines Zielobjekts (z. B. `jörg` mit 105 Controls) zu Testzwecken auf Zufalls-Umsetzungswerte zu setzen, konnte der Agent über `propose_batch` höchstens 8 Controls bündeln; 97 Controls blieben auf `Offen` (im ersten sichtbaren Ausschnitt erschien nur `ARCH.2.3` als `Umgesetzt`). Zusätzlich feuerte `ssp_ausfuellen.html` bei jedem `pagehide` ohne Dirty-Prüfung einen ungedrosselten Autosave, der `last-modified` neu stempelte und mit `persistVirtualSetStore` / `ssp-editor-workspace.json` konkurrieren konnte.
  2. In `ssp_ausfuellen.html` ließen sich in der linken Navigationsleiste (`#sidebar`) weder der Filter-Container (`Komponenten Filter`) noch die Komponentenliste (`#sb-comp-nav`) scrollen; die Filter-Dropdowns wurden auf `0–90 px` zusammengequetscht und abgeschnitten.
- **Ursache:**
  - `forgotten`: Es fehlte ein deterministisches Massen-/Testbefüllungswerkzeug (`propose_ssp_bulk_implementation`), das alle über `links[rel="profile"]` und `implemented-requirements` aufgelösten Soll-Controls einer Komponente in einer einzigen Freigabekarte belegt; `propose_batch` war zudem hart auf 8 Schritte begrenzt.
  - `mismatch`: `ssp_ausfuellen.html` überschrieb bei jedem `pagehide` ohne Änderungserkennung `ssp.metadata['last-modified']` und speicherte parallel `workspace` + `ssp`, während `persistVirtualSetStore` `ssp-editor-workspace.json` nicht mitsynchronisierte. In `#sidebar` (`display: flex; flex-direction: column`) fehlte `flex-shrink: 0` auf den Kind-Elementen; zusammen mit `overflow-hidden` auf dem Filter-Container schrumpfte Flexbox den Filter-Block auf `clientHeight: 0` und verhinderte zugleich das Überlaufen/Scrollen von `#sidebar`.
- **Regressionstest:** `tests/regression.spec.mjs` — `#28 ERRATA E-005: Sidebar-Scroll in ssp_ausfuellen (beide DIVs ungeschrumpft & scrollbar) + propose_ssp_bulk_implementation (alle Komponenten-Controls + kein pagehide-Overwrite)`

---

## E-006 · SSP-Status `not-implemented` schreibt ungeprüft `not-satisfied`-Befunde in Assessment Results (`AR`)

- **Datum:** 2026-12-09
- **Betroffene Versionen:** `pruefung_ap_ar.html` ≤ build 9.7.7, `ssp_ausfuellen.html` ≤ v1.7.10, `gpp-agent.js` ≤ 1.2.1
- **Behoben in:** `pruefung_ap_ar.html` build 9.7.8, `ssp_ausfuellen.html` v1.7.11, `gpp-agent.js` 1.2.2, `skills/gs-plusplus-katalogarbeit.skill` (Grundregel 11)
- **Klassen:** `algorithm` + `mismatch`
- **Symptom:**
  1. Wurde ein Control im SSP auf `not-implemented` („Nicht umgesetzt") gesetzt, trugen `initSSP()` und `mergeSSP()` in `pruefung_ap_ar.html` beim Laden des SSP automatisch ein Prüfurteil `status: 'not-satisfied'` samt Risiko-Text in `S.findings` ein; der nachfolgende `liveSync()` erzeugte daraus ungefragt ein `AR`-Artefakt mit Prüfbefunden, obwohl kein Prüfer jemals ein Urteil gefällt hatte.
- **Ursache:**
  - `algorithm` + `mismatch`: `initSSP()` und `mergeSSP()` koppelten die Betreiber-Selbstauskunft (`SSP`, Rolle `bearbeiter`) direkt an das Prüfurteil (`AR`, Rolle `pruefer`) und verletzten damit die fachliche Unabhängigkeit beider OSCAL-Artefakte sowie das Vier-Augen-Prinzip.
- **Regressionstest:** `tests/regression.spec.mjs` — `#29 ERRATA E-006: Strikte Artefakt-Unabhaengigkeit zwischen SSP und AR (not-implemented im SSP erzeugt 0 AR-Befunde in initSSP, mergeSSP und liveSync)`

---

## E-007 · Veraltete `ssp-editor-workspace.json`-Schattenkopie überdeckt aktuellen SSP in `ssp_ausfuellen.html` und Iframes cachen alte Werkzeugstände

- **Datum:** 2026-12-09
- **Betroffene Versionen:** `ssp_ausfuellen.html` ≤ v1.7.11, `gpp-agent.js` ≤ 1.2.2, `gpp-core.js` ≤ 4.6, `index.html` ≤ v1.10
- **Behoben in:** `ssp_ausfuellen.html` v1.7.12, `gpp-agent.js` 1.2.3, `gpp-core.js` 4.7, `index.html` v1.11
- **Klassen:** `mismatch` + `forgotten`
- **Symptom:**
  1. In `pruefung_ap_ar.html` wurden Controls bereits korrekt als `not-implemented` („Nicht umgesetzt" aus dem aktuellen `SSP`-Artefakt) angezeigt, während `ssp_ausfuellen.html` dieselben Controls noch als `Offen` darstellte, bis `Strg+Umschalt+R` gedrückt wurde.
- **Ursache:**
  - `mismatch`: `pruefung_ap_ar.html` prüfte die Aktualität seines Workspaces über den Inhaltshash (`ssp.sha256 !== ws.data.sspSha`), während `ssp_ausfuellen.html` kein `sspSha` im `ssp-editor-workspace.json` speicherte, nur `ssp.updatedAt > ws.updatedAt` verglich und bei laufender Sitzung externe `artefacts:touch`-Updates ignorierte. War `ws.updatedAt >= ssp.updatedAt` (z. B. durch Millisekunden-Gleichstand oder verzögerten `pagehide`-Write), überdeckte die alte `ws.data.sspData`-Kopie das aktuelle `SSP`-Artefakt.
  - `forgotten`: `index.html` setzte `frame.src = app.file` ohne `?v=${APP_VERSION}` und `gpp-core.js` lud `gpp-agent.js` mit unveränderter Kern-Versionsnummer, sodass Browser auf GitHub Pages (`max-age=600`) beim Tabwechsel gecachte Vorversionen luden.
- **Regressionstest:** `tests/regression.spec.mjs` — `#30 ERRATA E-007: ssp_ausfuellen gleicht Workspace per sspSha statt updatedAt ab, aktualisiert bei externem SSP-Touch live und nutzt Cache-Buster`

---

## E-008 · UUID-Explosion beim SSP-Reimport, Prozess-Duplikat bei Commit-Pin-Wechsel und ungültiger OSCAL-Komponententyp bei `ohneKategorie`

- **Datum:** 2026-12-15
- **Betroffene Versionen:** `ssp_generator.html` ≤ V5.19.3
- **Behoben in:** `ssp_generator.html` V5.20.0
- **Klassen:** `forgotten` + `mismatch` + `algorithm`
- **Symptom:**
  1. Beim wiederholten Öffnen/Re-Import eines aus der KI-Dokumentanalyse erzeugten SSP wuchs `system-implementation.components` exponentiell an (z. B. 435 Komponenten mit nur 103 eindeutigen UUIDs — Assets 5–6-fach mit identischer UUID dupliziert).
  2. Wechselte die URL eines Prozess-Profils (z. B. von `main` auf einen gepinnten Commit-SHA oder nach einem Repin), entstand eine zweite `Prozess: …`-Komponente derselben Praktik mit neuer UUID; der Alt-Eintrag besaß unter „Methodik & Assets“ keine passende Checkbox und ließ sich nicht mehr löschen.
  3. Assets ohne Zielobjektkategorie (`ohneKategorie`) schrieben den deutschen Freitext aus der KI-Analyse (z. B. `"Endgeräte"`, `"Fahrzeuge"`) roh in das OSCAL-Feld `component.type` statt auf das zulässige OSCAL-1.2.2-Typvokabular abzubilden.
  4. In `mapAIDocumentAnalysis()` ließ `findEntry()` ein zweites Asset mit gleichem `name` und anderer `sourceId` (z. B. `S207 Webserver` nach `A203 Webserver`) über die `||`-Bedingung das erste Asset überschreiben und ließ das zweite ungemappt; zudem fehlten in `DEFAULT_MAPPING_PROMPT` und `KATEGORIE_ZUORDNUNGSHINWEISE` klare Abgrenzungen gegen falsch etikettierte Rohspalten (`documentCategory` wie „Endgeräte“ für Firewalls/Server/Drucker) sowie die GS++-Schichttrennung (Dienst vs. Server-Hardware).
- **Ursache:**
  - `forgotten`: `importFromSSPAndProfile()` stellte das Prop `source-id` (Namespace `ai-document-analysis`) bei profilgebundenen Komponenten nicht wieder her und deduplizierte `bpState.components` nicht nach UUID; unmittelbar danach prüfte `applyAIMappingsToWorkspace()` vorhandene Assets nur über `sourceId` (ohne Fallback auf `component.id === asset.componentUuid`), sodass jedes Neuladen alle KI-Assets erneut anhängte.
  - `mismatch`: `bpState.praktiken` war über die vollständige URL statt das kanonische Praktik-Kürzel indiziert; zudem wurden in „Methodik & Assets“ abgewählte KI-Prozesse nicht in `bpState.aiAnalysis.processes` als entfernt markiert, sodass `applyAIMappingsToWorkspace()` und `appendAIComponent()` sie wieder herstellten bzw. doppelt ausgaben.
  - `algorithm`: `generateSSP()` nutzte `(c.ohneKategorie && c.aiComponentType)` direkt als `component.type` statt `mapFreeTextComponentType(c.aiComponentType)` samt `component-type-original`-Prop; `findEntry()` kombinierte `sourceId`- und `name`-Treffer in einem einzigen `list.find()` statt zweistufig (`sourceId` über die volle Liste, danach `name` nur ohne abweichende `sourceId`), und `mapAIDocumentAnalysis()` sandte die rohe Tabellenspalte als autoritatives `componentType` statt `documentCategory`.
- **Regressionstest:** `tests/regression.spec.mjs` — `#31 ERRATA E-008: SSP-Reimport ohne UUID-Explosion, kanonische Praktik-Deduplizierung & loeschbare KI-Prozesse sowie gueltiger OSCAL-Komponententyp bei ohneKategorie`

---

## E-009 · Verzerrte Control-Zählung (`PLACEHOLDER`, AP+AR-Addition, Multi-Import-Doppelzählung, Tailoring-120-Limit) und fehlende Methodik-`SOLLTE`-Controls

- **Datum:** 2026-12-15
- **Betroffene Versionen:** `index.html` ≤ v1.12, `ssp_generator.html` ≤ V5.19.3, `ssp_ausfuellen.html` ≤ v1.7.12, `pruefung_ap_ar.html` ≤ build 9.7.8, `Gpp-ai-tool/src/pipeline/stage_gpp.py` (Methodik-Profile vor `84fcf68c`)
- **Behoben in:** `index.html` v1.13, `ssp_generator.html` V5.20.0, `ssp_ausfuellen.html` v1.7.13, `pruefung_ap_ar.html` build 9.7.9, `gpp-core.js` 4.9, `stage_gpp.py` + `methodik_process_profile[_enhanced].json` (`84fcf68c`)
- **Klassen:** `algorithm` + `data` + `forgotten`
- **Symptom:**
  1. Die Reiter-Zähler in `index.html` und Gruppen-Überschriften im Tailoring zeigten unstimmige Control-Zahlen: `Prüfung (AP/AR)` addierte AP und AR zusammen, `SSP-Generator`/`SSP ausfüllen` meldeten nur `implemented-requirements.length` (oft `1` wegen `PLACEHOLDER` statt der über Komponenten-Profile eingebundenen Controls), Mehrfach-Importe in Profilen zählten überlappende Controls doppelt, `pruefung_ap_ar.html` übernahm `PLACEHOLDER` in `S.allCids`, und die Tailoring-Gruppenüberschrift zeigte das Seitenlimit `120` statt der echten Gruppengröße.
  2. Alle 19 `SOLLTE`-Controls der Methodik-Praktiken (`GC`, `STM`, `UMS`, `VRB`, `PERF`, z. B. `VRB.6.2` und `VRB.7.1`) fehlten in `methodik_process_profile[_enhanced].json` und landeten stattdessen in separaten optionalen `*_process_profile`-Dateien.
- **Ursache:**
  - `algorithm`: `countControls()` und `syncBlueprint()` summierten Array-Längen ohne Set-Deduplizierung und ohne Ausschluss von `PLACEHOLDER`; `refreshArtefacts()` summierte `ap` + `ar`; `syncGeneratedSSP()` und `ssp_ausfuellen.html` speicherten nur `implemented-requirements.length` als `meta.controls` statt des gesamten eindeutigen SSP-Scopes; `renderTailoredList()` druckte `visible.length` statt `group.controls.length`.
  - `data`: `_process_control()` in `stage_gpp.py` leitete Controls ohne `target_object_categories` ausschließlich bei `modal_verb == "MUSS"` nach `Methodik`, obwohl die gesamte Klasse `BSI-Methodik-Grundschutz-plus-plus` (inkl. ihrer 19 `SOLLTE`-Controls) per Definition keine Zielobjektkategorien trägt.
- **Regressionstest:** `tests/regression.spec.mjs` — `#32 ERRATA E-009 / Issue #67: Tailoring-Parameter inline, KI-Zwischenstand ohne confirm(), Asset-Bearbeitung, Custom-CDef aus Set, Prompt-Auto-Registrierung & konsistente Control-Zaehlung`






