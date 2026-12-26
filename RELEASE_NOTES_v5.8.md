# Grundschutz++ OSCAL Tools – Version 5.8 (SdT-ID-Schema `_<uuid>`, Drift-Watch 2026-12-18)

Version 5.8 löst Issue #69 und zieht Pipeline und Profile auf den **Stand `6d4a2b8b` der Stand-der-Technik-Bibliothek** (Rolling Publication, Merge des BSI-PR #129 vom 2026-12-18). Die Bibliothek hat dabei das ID-Schema aller veröffentlichten Kataloge umgestellt: Controls, Gruppen und Parameter heißen jetzt `_<alt-identifier-UUID>`, die lesbare ID (`GC.1.1`) steht in der neuen Prop `label`. Zusätzlich sind **49 Controls umnummeriert** (BER, DET, NOT), **36 alte Labels bezeichnen jetzt ein anderes Control** (`DET.4.10` ist das frühere `DET.4.9`) und **13 Controls neu** (1001 → 1014). Deshalb wurden alle Profile und Pipeline-Caches über die `alt-identifier`-Tabelle in einem Durchgang auf die neuen IDs umgeschrieben – nie über das Label – und die Pipeline zeigt dem Modell wieder lesbare Labels.

## Was sich in der Bibliothek geändert hat (088a667/dc44ea4f → 6d4a2b8b)

| Element | vorher | jetzt |
|---|---|---|
| Control-`id` | `GC.1.1` | `_80351189-6ffc-495e-a995-6219b9704724` (= `_` + `alt-identifier`) |
| lesbare ID | die `id` selbst | Prop `label` am Control |
| Gruppen-`id` / -`label` | `GC.1` / `1` | `_<uuid>` / `GC.1` |
| Statement-Part | `GC.1.1_stm` | `_<uuid>_smt` |
| Guidance-Part | `GC.1.1_gdn` | `_<uuid>_gdn` (Ausnahme `DET.5.8.2`: nackte UUID) |
| Parameter-`id` | `gc.1.1-prm1` | `_<param-alt-identifier>` (Ausnahme `risk.1.1-prm1`) |
| Link-`href` | `#GC.2.2` | `#_<uuid>` |
| `oscal-version` | 1.1.3 | 1.2.3 |

- **Umnummerierung (49 Controls, UUIDs stabil).** BER.3.16–19 wandern unter `BER.3.5` (`BER.3.5.1`–`.4`), BER.3.20–25 rücken auf `BER.3.16`–`.21`, `BER.5.12`–`.14` werden `BER.5.1.3`, `BER.5.2.1`, `BER.5.3.1`; in DET.4 rücken `DET.4.5`–`DET.4.19` um eins auf, `DET.3.6` wird `DET.3.9`; in NOT.3 und NOT.4 werden 15 Controls umsortiert (`NOT.4.10` → `NOT.4.6.1`). Die vollständige Tabelle alt → neu samt Labels steht in `hilfsdateien/control_id_moves_dc44ea4_6d4a2b8.json` (`labels`, `wiederverwendete_labels`).
- **Neu (13 Controls):** `ASST.5.8`, `BER.5.1.2`, `DET.3.2.7`, `DET.3.6`, `DET.4.5`, `DET.5.8.2`, `KONF.4.6`, `NOT.3.4`, `NOT.3.5.1`, `NOT.3.6`, `REA.2.6.2.2`, `REA.2.7`, `SENS.2.9`.
- **Risikomanagement:** Die Praktik `RISK` ist in `practices.csv` durch `RRM`, `RBU`, `RBT`, `RUDK` ersetzt; im Anwenderkatalog behalten die vier Risiko-Controls ihre Labels `RISK.1.x`, hängen aber unter den Gruppen `RRM` und `RBT`.
- **Pfad:** `control_layer/WLAN-Einzelplatz-und-Gastnetze/` heißt jetzt `control_layer/WLAN-Personal-und-Gastnetze/`.
- Keine von den Werkzeugen gelesene Prop ist entfallen; neu sind `practice` (am Statement) und `sort-id` (an Top-Level-Gruppen).

## Umschreiben über `alt-identifier` (`remap_control_ids.py` 1.2.0)

- `derive` erkennt den Schemawechsel (`schema_wechsel`) und schreibt neben `controls` (alte ID → `_<uuid>`) und `params` die Tabelle `labels` (alte ID → neues Label, nur wo verschieden) und `wiederverwendete_labels`.
- `apply` ersetzt in JSON-Dateien ID-Literale exakt (`with-ids`, `control-id`, `by-id` mit `_stm` → `_smt`, `-m1_custom`-Gruppen, `#`-Links, `param-id`) und in Titeln, Linktexten und Fließtext die alte ID durch das **neue Label** – in einem Durchgang, damit wiederverwendete Labels nicht doppelt wandern. Pin, SHA-256 und die Resource-UUID der Back-Matter (`1743f782…` → `6ac44b3c-472f-50ec-9f9f-be5f03591af1`) werden mit umgestellt. `--ignore-commit` lässt den ED23-Pin bei der Quellstand-Prüfung außen vor.
- **Profile:** 256 Profile in `ED23-Baustein-profile/DE` und `Zielobjektkategorien/profile` sowie der NG-Ergänzungskatalog (Statement-Parts jetzt `NG-…_smt`, neuer SHA-256 `4f0f354a…` in den importierenden Profilen). Ergebnis: 0 veraltete IDs; `ED23-Baustein-profile/pruefe_export.py` gegen den neuen Anwenderkatalog: 194 Profile, 69 NG-Controls, 0 Befunde.
- **Pipeline-Caches:** `ed23_baustein_abgleich.json`, `ed23_maturity_cache.json`, `gpp_ed23_anforderungen.json`, `ed23_satz_abdeckung.json`, `prozessbausteine_mapping.json` (auch die Kopie in `Gpp-ai-tool/src/assets/json/`), `gpp_iso27001_2022_mapping.json`, `gpp_c5_2026_mapping.json`, `gpp_enisa_nis2_mapping.json`. `ed23_gap_analyse.json` ist ein datierter Bericht über mehrere ältere Katalogstände und bleibt unverändert; er entsteht mit `scripts/analyze_ed23_coverage.py` neu.
- **Zielobjekt-Pools:** `zielobjekt_controls.json` deterministisch neu erzeugt (Stufe 1 gegen den neuen Pin); die 13 neuen Controls stehen in 14 Zielobjekt- und 5 Praktiken-Basisprofilen (z. B. `SENS.2.9` bei Mitarbeitenden, `NOT.3.4` bei Gebäuden und Räumen, `DET.3.2.7`/`KONF.4.6` bei IT-Systemen). `DET.4.6` (vorher `DET.4.5`) trägt jetzt die Zielobjektkategorie Daten und verlässt das DET-Prozessprofil; der verwaiste Reifegrad-Alter im `_enhanced`-Profil wurde entfernt.

## Pipeline (`Gpp-ai-tool`)

- Pin `GPP_CATALOG_PIN_COMMIT` = `6d4a2b8b9cd9764ae8d7ddb94986758ed3cfaca5`, SHA-256 `ae9cdc7f…` (`src/constants.py`). `ITGS_PIN_COMMIT` bleibt: das BSI-Mapping ITGS → GS++ ist im neuen Stand nur teilweise umgestellt (156 von 1169 Zielen `_<uuid>`, 67 Labels veraltet).
- Neue Helfer `control_label()` und `gpp_id_lookup()` in `utils/oscal_utils.py`: Prompts, Korpora und Tabellen zeigen das Label, Antworten des Modells werden über Label **oder** ID auf die Katalog-ID zurückgeführt (Stufen ED23-Anforderungen, Satzabdeckung, Relationen, Baustein-Abgleich, Prozessbausteine, ED23-/Prozess-Profile, Standard-Mappings). Der Eingabe-Hash der ED23-Anforderungen hängt am Label, damit unveränderte Controls ihren Checkpoint behalten.
- Statement-Parts des NG-Katalogs heißen `…_smt`; Linktexte auf den Anwenderkatalog nennen das Label. Praktik-Präfixe kommen aus dem Label; `RRM`, `RBU`, `RBT`, `RUDK` zählen zu den Methodik-Praktiken ohne Zielobjektkategorie.
- `test_stage_base_process_enhanced` schreibt nicht mehr in den echten Reifegrad-Cache.

## Werkzeuge der Sammlung

Alle Werkzeuge lesen **beide Schemas** (`dc44ea4f` und `6d4a2b8b`): Anzeige, Sortierung, Filter, Suche und KI-Prompts nutzen das Label, OSCAL-Referenzen (`control-id`, `by-id`, `param-id`, `href`) behalten die echte ID; Antworten des Modells werden über Label oder ID zurückgeführt.

- **Neue Helfer in `gpp-core.js` (5.0):** `gppControlLabel`, `gppGroupLabel` (volles Gruppen-Label `GC.1` in beiden Schemas), `gppPracticeOf`, `gppCompareLabels` (natürliche Sortierung), `gppStatementPartId` (echter Statement-Part, sonst `…_smt`) und `gppControlIndex` (Auflösung über ID, Label, `alt-identifier` oder Part-ID; die ID hat Vorrang). `gppMappings.useCatalog()` löst ITGS-Mapping-Ziele als ID oder Label auf.
- **SSP-Generator, SSP ausfüllen, Prüfung AP/AR, POA&M, Baustein→Profil, Katalogarbeit-Assistent:** Label-Anzeige und -Sortierung, Parameter-Filter über die eigenen Parameter-IDs des Controls, neue eigene Controls mit `_smt`. Die Praktiken `RRM`, `RBU`, `RBT`, `RUDK` zählen zu den Methodik-Praktiken.
- **GS++ Explorer:** Der WLAN-Personal-Katalog kommt pin-abhängig aus `WLAN-Einzelplatz-und-Gastnetze` (bis `dc44ea4f`) oder `WLAN-Personal-und-Gastnetze`; Praktik-Namen für die neuen Risiko-Praktiken; `related`-Links springen auf die echte ID und zeigen das Label.
- **Einzelwerkzeuge:** `mindeststandard-oscal.html` mit eigenen Label-Helfern und den neuen Risiko-Praktiken; `ssp_generator_ed23.html` schreibt eigene Statement-Parts als `_smt`.

| Anwendung | Version |
|---|---|
| Gemeinsamer Kern (`gpp-core.js`) | 5.0 · Cache-Buster `v=5.0` |
| SSP-Generator / Editor (`ssp_generator.html`) | V5.21.0 |
| SSP ausfüllen / Grundschutzcheck (`ssp_ausfuellen.html`) | v1.7.14 |
| Prüfung AP/AR (`pruefung_ap_ar.html`) | build 9.7.10 |
| POA&M-Generator (`abarbeiten_POAM_generator.html`) | v2.10 |
| Baustein → Profil (`Baustein_2_Profile.html`) | 0.12.5 |
| Katalogarbeit-Assistent (`gpp-agent.js`) | 1.2.4 |
| GS++ Explorer (`GSpp-Viewer.html`) | v9.17 |
| Mindeststandard → OSCAL (`one-page-apps`) | v1.5 (build 1.5.0) |
| SSP-Generator Edition 2023 (`one-page-apps`) | V1.6.2 |
| OSCAL ID-Migrator (`one-page-apps/oscal-id-migrator.html`) | v1.0.0 |

`gpp-core.js` springt auf 5.0 statt 4.10, weil die Seiten die Kernversion numerisch prüfen (`Number("4.10")` wäre 4.1 und damit kleiner als die geforderte 4.3). Nach dem Update einmal mit `Strg+F5` neu laden. `GS++-oscal-app.zip` ist neu gebaut und byte-identisch zum Arbeitsstand.

## Noch offen

- **Mindeststandards** bleiben mit `one-page-apps/mindeststandard-oscal.html` auf `dc44ea4f`; beim Umpinnen mit `mindeststandards/repin.py` und `--id-map hilfsdateien/control_id_moves_dc44ea4_6d4a2b8.json` umstellen (betrifft die aufgelösten `*.catalog.json`, die den neuen Katalogtext brauchen).
- **Inhaltlicher Neuabgleich (Modelllauf):** Die 13 neuen und die 20 umformulierten Controls sind noch nicht gegen die Edition 2023 abgeglichen (`stage_ed23_anforderungen` inkrementell, danach Relationen und Stufe 8); bis dahin enthalten die ED23-Baustein-Profile die neuen Controls nicht.

## Nachtrag (2026-12-26) – Release-Manifest `release-5.8`, Werkzeug-Pins & ID-Migrator

- **`gpp-core.js`:** Neues Standard-Manifest **`release-5.8`** (`BSI SdT 6d4a2b8b`, Katalog-SHA-256 `ae9cdc7f…`, Resource-UUID `6ac44b3c-472f-50ec-9f9f-be5f03591af1`, Tools-Commit `7f2b05a0`). `release-5.2` (`dc44ea4f` / `84fcf68`) bleibt in den Einstellungen wählbar; `bsiItgsMap` bleibt auf `dc44ea4f`.
- **Werkzeuge (`GS++-oscal-app/`):** Katalog- und Selbst-Pins in `GSpp-Viewer.html` (inkl. `WLAN-Personal-und-Gastnetze`), `ssp_generator.html`, `Baustein_2_Profile.html`, `ssp_ausfuellen.html`, `pruefung_ap_ar.html`, `abarbeiten_POAM_generator.html` und `gpp-agent.js` auf `6d4a2b8b` / `7f2b05a0` umgestellt und `GS++-oscal-app.zip` neu gebaut.
- **Browser-Migrationswerkzeug (`one-page-apps/oscal-id-migrator.html`, v1.0.0):** Eigenständige One-Page-App (ohne KI / ohne Server) für die Stapel-Migration eigener SSP-, Profil-, AP-, AR-, POA&M- und CDef-JSON-Dateien über `alt-identifier` inkl. Diff-Vorschau, Zielkatalog-Prüfung, Idempotenz-Schutz und ZIP-Download (auch direkt als Release-Asset angehängt).

## Hinweis für eigene SSPs und Profile

OSCAL referenziert Controls über ihre ID. Dateien gegen `dc44ea4f` bleiben unter ihrer Commit-URL korrekt auflösbar. Wer bestehende SSPs, Profile, APs, ARs oder POA&Ms auf `6d4a2b8b` heben will, nutzt das eigenständige Browser-Werkzeug `one-page-apps/oscal-id-migrator.html` oder auf der Kommandozeile `remap_control_ids.py apply --moves hilfsdateien/control_id_moves_dc44ea4_6d4a2b8.json <datei>` – **nicht** Suchen/Ersetzen über das Label, denn 36 alte Labels bezeichnen im neuen Katalog ein anderes Control.
