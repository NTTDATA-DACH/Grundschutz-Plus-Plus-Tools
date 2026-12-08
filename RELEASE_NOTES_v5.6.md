# Grundschutz++ OSCAL Tools 5.6

Version 5.6 stellt die aktiven BSI-Katalogquellen und das ITGS-Mapping auf den Commit `685defc38c3ecbe5534bee922244c4b105c7d218` um. Katalog und Mapping werden weiter gegen ihren SHA-256 geprüft. Neue Katalogreferenzen verwenden die aus der neuen URL abgeleitete Resource-UUID `e064929a-7795-5537-be40-cccbebfbca62`.

Der SSP-Generator und das Mindeststandard-Werkzeug lesen die UUID eines Mapping-Ziels jetzt aus `alt-identifier`. Für ältere Mappings bleibt `oscal_uuid` lesbar. Ziele ohne auflösbare Katalogreferenz werden übersprungen und protokolliert. Im neuen Mapping betrifft das 16 Verweise auf das im Katalog fehlende `VRB.1.2`.

`mindeststandards/repin.py` aktualisiert beim Wechsel der GSMap-URL jetzt auch deren Hash. Die Mapping-Parser in diesem Skript und in `stage_ed23_relationen.py` benötigen die entfernten Props `itgs_id`, `elementare_gefaehrdung` und `cia` nicht. `stage_ed23_relationen.py` verarbeitet die eigene Mapping-Datei des Tools, nicht die amtliche ITGS-Datei.

Bestehende generierte Profile und aufgelöste Mindeststandard-Kataloge behalten ihre bisherigen Quellen-Pins. Die Auswahl der Controls wird durch diesen Release nicht neu erzeugt. Die optional vorgeschlagene Webserver-Auswahl bleibt unverändert.

Die Quellenprüfung `check_pins.py` unterscheidet historische Export-Pins von aktiven Laufzeit-Pins. Widersprüche zwischen aktiven Quellen bleiben Fehler. Die ED23-Abdeckungsanalyse verwendet jetzt dieselben ITGS-Pins wie die Pipeline.

| Komponente | Version |
|---|---|
| Gemeinsamer Kern | 4.7 |
| SSP-Generator | V5.20.0 |
| Mindeststandard-Werkzeug | 1.5.0 |
| Python-Pipeline | 5.6.0 |

Die HTML-Werkzeuge laden den Kern mit dem neuen Cache-Buster `gpp-core.js?v=4.7`. Das ZIP-Paket enthält denselben Stand wie die Quelldateien.

Die gezielten Re-Pin-Tests und die WLAN-Darstellung im Explorer wurden geprüft. Der bestehende Browser-Test `#26` zur mobilen Filter-Navigation scheitert auch auf dem unveränderten Vorgängerstand: Nach dem Fokussieren bleibt `sec-meta` statt `sec-tailoring` aktiv. Dieser Fehler ist in 5.6 unverändert.

Unter Windows meldet `check_pins.py --no-fetch` außerdem zwei bestehende Hash-Abweichungen an den lokalen C5- und NIS2-Katalogen, wenn Git sie mit CRLF auscheckt. Die unveränderten Git-Blobs entsprechen den gepinnten Hashes. Die aktiven BSI-Pins sind untereinander konsistent; ihre neuen Hashes wurden gegen die heruntergeladenen Upstream-Dateien geprüft.
