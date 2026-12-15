# Grundschutz++ OSCAL Tools – Version 5.7 (SSP-Generator-Verbesserungen, Methodik-Profile, Prompt-Verwaltung und ERRATA E-004 bis E-009)

Version 5.7 bündelt die Verbesserungen aus Issue #67 in der `GS++-oscal-app`, vervollständigt die Methodik-Profile um alle 19 `SOLLTE`-Anforderungen der Methodik-Praktiken (`GC`, `STM`, `UMS`, `VRB`, `PERF`) und schließt sämtliche im Fehlerregister dokumentierten Bugs `E-004` bis `E-009` (einschließlich der C5:2026-Bereinigung aus #63).

## Änderungen im SSP-Generator (`ssp_generator.html` V5.20.0)

- **Gesetzte Parameter im Tailoring sichtbar:** Im Control-Text werden `{{ insert: param, … }}`-Platzhalter durch den im Tailoring gesetzten Wert ersetzt und farbig hervorgehoben (`.tailoring-param-set`, Mindeststandard-Werte in Bernstein, Dark- & Light-Theme).
- **Kein blockierender Restore-Dialog + KI-Zwischenstand:** Die Rückfrage beim erneuten Öffnen nach einem Import entfällt, da der SSP automatisch aus dem aktiven Set geladen wird. In der KI-Dokumentanalyse sichert **„Zwischenstand abspeichern“** Dokumente, Klassifikationen und Extraktions-JSON in IndexedDB und als Set-Workspace (`ki-analyse-zwischenstand.json`).
- **Assets nachbearbeiten:** Bereits angelegte Zielobjekte lassen sich über den **✎-Knopf** jederzeit ändern (Name, Betriebsstatus, Schutzbedarf, Beschreibung, OSCAL-Komponententyp und nachträgliche Profilzuweisung bei `ohneKategorie`).
- **Custom CDefs aus dem aktiven Set:** In „4. Zielobjekte anlegen → Aus dem Arbeitsstand“ stehen jetzt neben Profilen auch hochgeladene Component Definitions (`kind: "component"`) bereit. Der CDef-Parser löst sowohl BSI-SdT-UUIDs (`_<uuid>`) als auch direkte G++- und Custom-Catalog-Control-IDs auf; `set://`-CDefs werden beim SSP-Reimport sauber wiederhergestellt. In `index.html` hebt **„⤒ Artefakt / Set hochladen“** den Upload eigener OSCAL-Dateien deutlicher hervor und übernimmt OSCAL-Titel sowie Control-Zahlen.
- **UUID-Explosion, Prozess-Duplikate und KI-Zuordnung (`ERRATA E-008`):**
  - `importFromSSPAndProfile()` stellt `source-id` bei profilgebundenen Komponenten wieder her und dedupliziert Komponenten nach UUID (unter Erhalt zusätzlicher Props wie `identified-risk` aus beschädigten Alt-SSPs); `applyAIMappingsToWorkspace()` gleicht zuerst per `componentUuid` ab; `generateSSP()` schützt den Export zusätzlich gegen doppelte UUIDs.
  - `bpState.praktiken` dedupliziert kanonisch per Praktik-Kürzel statt voller URL (kein Duplikat mehr bei Commit-Pin-Wechsel). In „Methodik & Assets“ abgewählte KI-Prozesse werden als `praktikRemoved` markiert und kehren beim Re-Import nicht zurück.
  - Komponenten mit `ohneKategorie` bilden Freitext-Typen (`"Endgeräte"`, `"Fahrzeuge"`) über `mapFreeTextComponentType()` auf gültige OSCAL-1.2.2-Komponententypen ab und sichern den Originaltext in `component-type-original`.
  - Zweistufiges `findAIMappingEntry()` verhindert, dass gleichnamige Assets mit unterschiedlicher `sourceId` (z. B. `A203 Webserver` vs. `S207 Webserver`) einander überschreiben; `DEFAULT_MAPPING_PROMPT`, `KATEGORIE_ZUORDNUNGSHINWEISE` und `documentCategory`-Übergabe schärfen die GS++-Schichttrennung.

## Methodik-Profile und Pipeline (`84fcf68`)

- `Gpp-ai-tool/src/pipeline/stage_gpp.py` ordnet alle Controls der Methodik-Praktiken (`GC`, `STM`, `UMS`, `VRB`, `PERF`, `RISK`) ohne `target_object_categories` — unabhängig vom Modalverb — direkt `Methodik` zu.
- `methodik_process_profile.json` und `methodik_process_profile_enhanced.json` enthalten jetzt alle **158** Methodik-Controls (inkl. `VRB.6.2`, `VRB.7.1`, `GC.3.1.2–4`, `GC.10.1.1`, `STM.3.1`, `UMS.1.2`, `PERF.2.1`, `PERF.3.1.1`, `PERF.3.2.1`, `PERF.4.1.1–8` samt Reifegrad-Alters); die 10 obsoleten Einzeldateien `gc/stm/ums/vrb/perf_process_profile[_enhanced].json` wurden entfernt und `gpp-core.js` (`4.9`) auf Commit `84fcf68c` umgepinnt.

## Prompts, Control-Zählung und Folgewerkzeuge (`ERRATA E-004` bis `E-009`)

- **Alle Prompts in `config.html` sofort editierbar:** Beim Öffnen meldet `config.html` fehlende Werkzeuge nebenwirkungsfrei über `?gpp_register_only=1` an, aktualisiert das `standard`/`angepasst`-Badge live und speichert Änderungen sofort bei `change`/`blur`.
- **Konsistente Control-Zählung (`ERRATA E-009`):** `index.html` (v1.13) dedupliziert Profil-Importe per `Set`, schließt `PLACEHOLDER` aus (ebenso `pruefung_ap_ar.html` 9.7.9) und addiert auf dem Reiter „Prüfung (AP/AR)“ nicht mehr AP und AR zusammen. `ssp_generator.html` und `ssp_ausfuellen.html` (v1.7.13) schreiben den eindeutigen Gesamt-Scope in `meta.controls`; die Tailoring-Gruppenüberschrift zeigt bei aktivem Seitenlimit `120 von N` statt nur `120`.
- **Weitere seit v5.6 auf `main` enthaltene Fixes:** Profilgebundene SSP-Komponenten im Agenten & `set://`-Auflösung (`E-004`, #58), `propose_ssp_bulk_implementation` & Sidebar-Scroll in `ssp_ausfuellen.html` (`E-005`, #59), strikte Trennung von SSP-Status und AR-Befunden (`E-006`, #60), `sspSha`-Abgleich und Cache-Buster (`E-007`, #61) sowie Bereinigung der doppelten `gc-undefined`-IDs im C5:2026-Katalog (#63, Pin `fd0e5273`).

## Versionen der Anwendungen

| Anwendung | Version |
|---|---|
| Gemeinsamer Kern (`gpp-core.js`) | 4.9 · Cache-Buster `v=4.9` |
| Übersicht (`index.html`) | v1.13 |
| SSP-Generator / Editor (`ssp_generator.html`) | V5.20.0 |
| SSP ausfüllen / Grundschutzcheck (`ssp_ausfuellen.html`) | v1.7.13 |
| Prüfung AP/AR (`pruefung_ap_ar.html`) | build 9.7.9 |
| Katalogarbeit-Assistent (`gpp-agent.js`) | 1.2.3 |
| GS++ Explorer (`GSpp-Viewer.html`) | v9.16 |

## Hinweise

- Alle HTML-Werkzeuge laden `gpp-core.js?v=4.9`; nach dem Update einmal mit `Strg+F5` neu laden.
- `GS++-oscal-app/GS++-oscal-app.zip` enthält alle 15 Distributionsdateien flach und byte-identisch zum Arbeitsstand.
- Regressionstests `#31` (E-008) und `#32` (E-009 / #67) wurden in `GS++-oscal-app/tests/regression.spec.mjs` ergänzt, sowie `test_process_control_methodik_sollte_without_target` in `Gpp-ai-tool/tests/test_stage_gpp_logic.py`.
