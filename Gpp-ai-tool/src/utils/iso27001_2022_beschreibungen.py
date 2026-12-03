"""
Eigene deutsche Kurzbeschreibungen der 123 Einheiten von ISO/IEC 27001:2022
(Klauseln 4-10, Annex A) bzw. der 93 Controls von ISO/IEC 27002:2022.

Die Texte sind von diesem Projekt aus Fachwissen frei formuliert. Sie geben den
Regelungsgegenstand je Einheit wieder und sind KEIN Normwortlaut und keine Übersetzung der
Normen. Die ID-Liste ist gegen die ISO-Referenzen der ENISA-Mapping-Tabelle zur
DVO (EU) 2024/2690 abgeglichen (siehe tests/test_target_catalogs.py).

Zweck: Zielkorpus für `stage_standard_mapping --target iso27001`, wenn kein lizenzierter
lokaler Normtext vorliegt. Die Annex-A-Controls A.5.1-A.8.34 entsprechen inhaltlich den
Controls 5.1-8.34 von ISO/IEC 27002:2022.
"""

from __future__ import annotations

from typing import Dict

BESCHREIBUNG_DE: Dict[str, str] = {
    # ── ISO/IEC 27001:2022, Klauseln 4–10 ───────────────────────────────────────────────
    "4.1": "Die Organisation ermittelt die internen und externen Rahmenbedingungen, die für ihren Zweck wichtig sind und beeinflussen, ob das ISMS seine Ziele erreicht.",
    "4.2": "Die Organisation bestimmt, welche Stakeholder für das ISMS relevant sind, welche Anforderungen diese stellen und welche davon über das ISMS erfüllt werden.",
    "4.3": "Die Organisation legt Grenzen und Anwendbarkeit des ISMS fest, berücksichtigt dabei Kontext, Stakeholder-Anforderungen sowie Schnittstellen und Abhängigkeiten zu anderen Organisationen und dokumentiert den Geltungsbereich.",
    "4.4": "Die Organisation baut ein Managementsystem für Informationssicherheit mit seinen Prozessen und deren Zusammenspiel auf, betreibt es, hält es aufrecht und verbessert es laufend.",
    "5.1": "Die oberste Leitung übernimmt sichtbar Verantwortung für das ISMS: Sie sorgt für Leitlinie und Ziele passend zur Strategie, für die Einbindung in die Geschäftsprozesse, für Ressourcen, vermittelt die Bedeutung der Informationssicherheit und unterstützt Führungskräfte und Verbesserung.",
    "5.2": "Die oberste Leitung erlässt eine Leitlinie zur Informationssicherheit, die zum Zweck der Organisation passt, einen Rahmen für Sicherheitsziele gibt, Verpflichtungen zur Erfüllung von Anforderungen und zur Verbesserung enthält, dokumentiert ist, intern bekannt gemacht und Interessierten bei Bedarf bereitgestellt wird.",
    "5.3": "Die oberste Leitung weist Verantwortlichkeiten und Befugnisse für sicherheitsrelevante Rollen zu und macht sie bekannt, insbesondere für die Normkonformität des ISMS und die Berichterstattung über dessen Leistung an die Leitung.",
    "6.1.1": "Bei der Planung des ISMS werden Risiken und Chancen bestimmt, die dessen Wirksamkeit betreffen; die Organisation plant Maßnahmen dazu, bindet sie in die ISMS-Prozesse ein und bewertet ihre Wirksamkeit.",
    "6.1.2": "Die Organisation legt ein Verfahren zur Risikobeurteilung fest und wendet es an: Kriterien für Risikoakzeptanz und Durchführung, vergleichbare und reproduzierbare Ergebnisse, Identifikation von Risiken für Vertraulichkeit, Integrität und Verfügbarkeit samt Risikoeigentümern, Analyse von Auswirkung und Eintrittswahrscheinlichkeit, Bewertung und Priorisierung; alles dokumentiert.",
    "6.1.3": "Die Organisation legt ein Verfahren zur Risikobehandlung fest und wendet es an: Behandlungsoptionen wählen, erforderliche Maßnahmen bestimmen und mit Annex A abgleichen, eine Erklärung zur Anwendbarkeit mit Begründungen erstellen, einen Risikobehandlungsplan aufstellen und die Zustimmung der Risikoeigentümer zu Plan und Restrisiken einholen.",
    "6.2": "Für relevante Funktionen und Ebenen werden messbare, zur Leitlinie passende Informationssicherheitsziele festgelegt, überwacht, kommuniziert und aktualisiert; geplant wird, was getan wird, mit welchen Ressourcen, wer verantwortlich ist, bis wann und wie das Ergebnis bewertet wird.",
    "6.3": "Änderungen am ISMS werden geplant und gesteuert durchgeführt, statt ungeordnet zu erfolgen.",
    "7.1": "Die Organisation bestimmt die Ressourcen, die für Aufbau, Betrieb, Pflege und Verbesserung des ISMS nötig sind, und stellt sie bereit.",
    "7.2": "Die Organisation bestimmt, welche Kompetenz Personen mit Einfluss auf die Informationssicherheit benötigen, stellt diese durch Ausbildung, Schulung oder Erfahrung sicher, ergreift bei Lücken Maßnahmen, prüft deren Wirksamkeit und bewahrt Nachweise auf.",
    "7.3": "Personen, die für die Organisation tätig sind, kennen die Sicherheitsleitlinie, ihren eigenen Beitrag zur Wirksamkeit des ISMS und die Folgen, wenn Vorgaben nicht eingehalten werden.",
    "7.4": "Die Organisation bestimmt den Bedarf an interner und externer Kommunikation zum ISMS: worüber, wann, mit wem und auf welchem Weg kommuniziert wird.",
    "7.5.1": "Das ISMS umfasst die von der Norm verlangten Dokumente sowie jene, die die Organisation selbst für die Wirksamkeit des ISMS als notwendig ansieht; der Umfang hängt von Größe, Komplexität und Kompetenz ab.",
    "7.5.2": "Beim Erstellen und Aktualisieren von Dokumenten werden angemessene Kennzeichnung und Beschreibung, ein geeignetes Format und Medium sowie Prüfung und Freigabe sichergestellt.",
    "7.5.3": "Dokumente und Aufzeichnungen des ISMS werden gelenkt: verfügbar und geeignet, wo sie gebraucht werden, geschützt vor Verlust der Vertraulichkeit, Fehlgebrauch und Integritätsverlust; geregelt sind Verteilung, Zugriff, Ablage, Änderungs- und Versionskontrolle, Aufbewahrung und Vernichtung, auch für externe Dokumente.",
    "8.1": "Die Organisation plant, verwirklicht und steuert die Prozesse zur Erfüllung der Sicherheitsanforderungen und zur Umsetzung der geplanten Maßnahmen, legt Kriterien dafür fest, hält Nachweise vor, steuert geplante Änderungen, bewertet ungewollte Änderungen und steuert extern bereitgestellte Prozesse, Produkte und Dienste.",
    "8.2": "Risikobeurteilungen werden in geplanten Abständen sowie bei wesentlichen Änderungen durchgeführt und ihre Ergebnisse dokumentiert.",
    "8.3": "Der Risikobehandlungsplan wird umgesetzt und die Ergebnisse der Risikobehandlung werden dokumentiert.",
    "9.1": "Die Organisation bestimmt, was überwacht und gemessen wird, mit welchen Methoden, wann, durch wen und wann die Ergebnisse analysiert und bewertet werden; sie bewertet die Sicherheitsleistung und die Wirksamkeit des ISMS und bewahrt Nachweise auf.",
    "9.2.1": "In geplanten Abständen finden interne Audits statt, die zeigen, ob das ISMS die eigenen Anforderungen und die der Norm erfüllt und wirksam umgesetzt und aufrechterhalten wird.",
    "9.2.2": "Die Organisation plant und betreibt ein Auditprogramm mit Häufigkeit, Methoden, Verantwortlichkeiten und Berichterstattung, legt Kriterien und Umfang je Audit fest, wählt objektive und unparteiische Auditoren, berichtet die Ergebnisse an die zuständige Leitung und bewahrt Nachweise auf.",
    "9.3.1": "Die oberste Leitung bewertet das ISMS in geplanten Abständen auf fortdauernde Eignung, Angemessenheit und Wirksamkeit.",
    "9.3.2": "In die Managementbewertung fließen ein: Stand früherer Maßnahmen, Veränderungen im Umfeld und bei Stakeholder-Anforderungen, Rückmeldungen zur Sicherheitsleistung (Abweichungen, Messergebnisse, Auditergebnisse, Zielerreichung), Rückmeldungen Interessierter, Ergebnisse der Risikobeurteilung, Stand der Risikobehandlung und Verbesserungsmöglichkeiten.",
    "9.3.3": "Die Managementbewertung führt zu dokumentierten Entscheidungen über Verbesserungsmöglichkeiten und notwendige Änderungen am ISMS.",
    "10.1": "Die Organisation verbessert Eignung, Angemessenheit und Wirksamkeit des ISMS fortlaufend.",
    "10.2": "Bei Abweichungen reagiert die Organisation, begrenzt und korrigiert die Folgen, ermittelt die Ursachen, prüft ob Ähnliches anderswo auftreten kann, setzt Korrekturmaßnahmen um, prüft deren Wirksamkeit, passt das ISMS bei Bedarf an und dokumentiert Abweichung, Maßnahmen und Ergebnisse.",

    # ── Annex A / ISO/IEC 27002:2022, Kapitel 5: organisatorische Maßnahmen ─────────────
    "A.5.1": "Eine übergeordnete Sicherheitsleitlinie und themenspezifische Richtlinien werden festgelegt, von der Leitung freigegeben, veröffentlicht, den Betroffenen bekannt gemacht und von diesen bestätigt sowie regelmäßig und bei wesentlichen Änderungen überprüft.",
    "A.5.2": "Rollen und Verantwortlichkeiten für Informationssicherheit werden nach Bedarf der Organisation festgelegt und zugewiesen.",
    "A.5.3": "Miteinander unvereinbare Aufgaben und Verantwortungsbereiche werden getrennt (Funktionstrennung), um Betrug, Fehler und das Umgehen von Kontrollen zu erschweren.",
    "A.5.4": "Die Leitung verlangt von allen Beschäftigten, Informationssicherheit gemäß Leitlinie, Richtlinien und Verfahren der Organisation anzuwenden.",
    "A.5.5": "Die Organisation baut Kontakte zu zuständigen Behörden auf und pflegt sie, etwa zu Aufsichts- und Strafverfolgungsbehörden.",
    "A.5.6": "Die Organisation pflegt Kontakte zu Interessengruppen, Sicherheitsforen und Fachverbänden, um Wissen und Warnungen auszutauschen.",
    "A.5.7": "Informationen über Bedrohungen der Informationssicherheit werden gesammelt und ausgewertet, um verwertbare Bedrohungserkenntnisse (Threat Intelligence) zu gewinnen.",
    "A.5.8": "Informationssicherheit wird in das Projektmanagement eingebunden: Risiken und Sicherheitsanforderungen werden in Projekten früh und durchgängig berücksichtigt.",
    "A.5.9": "Ein Verzeichnis der Informationen und zugehörigen Werte (Assets) einschließlich ihrer Eigentümer wird erstellt und aktuell gehalten.",
    "A.5.10": "Regeln für den zulässigen Gebrauch und Verfahren für den Umgang mit Informationen und Werten werden festgelegt, dokumentiert und umgesetzt.",
    "A.5.11": "Beschäftigte und externe Parteien geben bei Ende oder Änderung von Beschäftigung, Vertrag oder Vereinbarung alle Werte der Organisation zurück, die sich in ihrem Besitz befinden.",
    "A.5.12": "Informationen werden nach Schutzbedarf klassifiziert, ausgehend von Vertraulichkeit, Integrität, Verfügbarkeit und Anforderungen Interessierter.",
    "A.5.13": "Verfahren zur Kennzeichnung von Informationen entsprechend dem Klassifizierungsschema werden entwickelt und umgesetzt.",
    "A.5.14": "Regeln, Verfahren oder Vereinbarungen regeln die sichere Übertragung von Informationen über alle Übertragungswege innerhalb der Organisation und mit Externen (elektronisch, physisch, mündlich).",
    "A.5.15": "Regeln zur Steuerung des physischen und logischen Zugangs zu Informationen und Werten werden anhand geschäftlicher und sicherheitsbezogener Anforderungen festgelegt und umgesetzt (z. B. Need-to-know, Least Privilege).",
    "A.5.16": "Identitäten werden über ihren gesamten Lebenszyklus verwaltet: eindeutige Zuordnung, Vergabe, Änderung, Sperrung und Löschung, auch für technische und geteilte Identitäten.",
    "A.5.17": "Vergabe und Verwaltung von Authentisierungsinformationen (z. B. Passwörter, Schlüssel, Token) sind durch einen Prozess geregelt; Nutzer werden zum sicheren Umgang damit angewiesen.",
    "A.5.18": "Zugangs- und Zugriffsrechte werden nach den Zugangsregeln vergeben, regelmäßig überprüft, angepasst und bei Wegfall des Bedarfs entzogen.",
    "A.5.19": "Prozesse und Verfahren behandeln die Sicherheitsrisiken, die aus der Nutzung von Produkten und Diensten von Lieferanten entstehen.",
    "A.5.20": "Mit jedem Lieferanten werden je nach Art der Beziehung passende Sicherheitsanforderungen vereinbart und vertraglich festgehalten.",
    "A.5.21": "Prozesse und Verfahren behandeln Sicherheitsrisiken in der Lieferkette für IKT-Produkte und -Dienste, einschließlich Unterauftragnehmern und Weitergabe von Anforderungen.",
    "A.5.22": "Die Organisation überwacht, überprüft und bewertet regelmäßig die Sicherheitspraxis und Leistungserbringung ihrer Lieferanten und steuert Änderungen daran.",
    "A.5.23": "Prozesse für Beschaffung, Nutzung, Steuerung und Beendigung von Cloud-Diensten werden entsprechend den Sicherheitsanforderungen der Organisation festgelegt.",
    "A.5.24": "Die Organisation bereitet die Behandlung von Sicherheitsvorfällen vor: Prozesse, Rollen und Verantwortlichkeiten werden festgelegt, eingerichtet und bekannt gemacht.",
    "A.5.25": "Sicherheitsereignisse werden bewertet und es wird entschieden, ob sie als Sicherheitsvorfall einzustufen sind.",
    "A.5.26": "Auf Sicherheitsvorfälle wird nach dokumentierten Verfahren reagiert (Eindämmung, Behebung, Eskalation, Kommunikation).",
    "A.5.27": "Erkenntnisse aus Sicherheitsvorfällen werden genutzt, um die Sicherheitsmaßnahmen zu stärken und künftige Vorfälle unwahrscheinlicher oder weniger folgenreich zu machen.",
    "A.5.28": "Verfahren zur Identifikation, Sammlung, Erhebung und Aufbewahrung von Beweismitteln zu Sicherheitsereignissen werden festgelegt und umgesetzt (gerichtsverwertbare Beweissicherung).",
    "A.5.29": "Die Organisation plant, wie Informationssicherheit auch während Störungen und Krisen auf angemessenem Niveau aufrechterhalten wird.",
    "A.5.30": "Die Bereitschaft der IKT wird anhand der Geschäftskontinuitätsziele geplant, umgesetzt, gepflegt und getestet (Wiederanlauf, Wiederherstellungszeiten).",
    "A.5.31": "Gesetzliche, behördliche, regulatorische und vertragliche Anforderungen mit Bezug zur Informationssicherheit sowie das Vorgehen zu ihrer Erfüllung werden ermittelt, dokumentiert und aktuell gehalten.",
    "A.5.32": "Verfahren schützen Rechte an geistigem Eigentum, etwa durch Lizenzmanagement und Einhaltung von Urheber- und Nutzungsrechten.",
    "A.5.33": "Aufzeichnungen werden vor Verlust, Zerstörung, Fälschung, unbefugtem Zugriff und unbefugter Veröffentlichung geschützt, einschließlich Aufbewahrungsfristen.",
    "A.5.34": "Anforderungen an Privatsphäre und den Schutz personenbezogener Daten aus Gesetzen, Vorschriften und Verträgen werden ermittelt und erfüllt.",
    "A.5.35": "Der Ansatz der Organisation zur Informationssicherheit und dessen Umsetzung (Personen, Prozesse, Technik) werden in geplanten Abständen oder bei wesentlichen Änderungen unabhängig überprüft.",
    "A.5.36": "Die Einhaltung der Sicherheitsleitlinie, der themenspezifischen Richtlinien, Regeln und Standards wird regelmäßig überprüft.",
    "A.5.37": "Bedienabläufe für informationsverarbeitende Einrichtungen sind dokumentiert und stehen den Personen zur Verfügung, die sie benötigen.",

    # ── Kapitel 6: personenbezogene Maßnahmen ───────────────────────────────────────────
    "A.6.1": "Vor der Einstellung und danach fortlaufend wird der Hintergrund von Bewerbern und Personal überprüft, angemessen zu Geschäftsanforderungen, Klassifizierung der Informationen und Risiken sowie im Rahmen des geltenden Rechts.",
    "A.6.2": "Arbeitsverträge nennen die Verantwortlichkeiten der Beschäftigten und der Organisation für die Informationssicherheit.",
    "A.6.3": "Beschäftigte und relevante Externe erhalten passend zu ihrer Aufgabe Sensibilisierung, Ausbildung und Schulung zur Informationssicherheit sowie regelmäßige Auffrischung zu Richtlinien und Verfahren.",
    "A.6.4": "Ein formal festgelegter und bekannt gemachter Prozess regelt Maßnahmen gegen Personal und andere Beteiligte, die gegen Sicherheitsrichtlinien verstoßen haben.",
    "A.6.5": "Sicherheitspflichten, die nach Ende oder Wechsel der Beschäftigung fortgelten, werden festgelegt, durchgesetzt und den Betroffenen mitgeteilt.",
    "A.6.6": "Vertraulichkeits- oder Geheimhaltungsvereinbarungen, die den Schutzbedarf der Organisation abbilden, werden festgelegt, dokumentiert, regelmäßig überprüft und von Personal und Externen unterzeichnet.",
    "A.6.7": "Sicherheitsmaßnahmen schützen Informationen, auf die Personal bei der Arbeit außerhalb der Räumlichkeiten der Organisation zugreift, die es dort verarbeitet oder speichert (mobiles Arbeiten, Homeoffice).",
    "A.6.8": "Die Organisation stellt einen Weg bereit, über den Personal beobachtete oder vermutete Sicherheitsereignisse zeitnah melden kann.",

    # ── Kapitel 7: physische Maßnahmen ──────────────────────────────────────────────────
    "A.7.1": "Sicherheitszonen mit definierten Außengrenzen schützen Bereiche, in denen sich Informationen und zugehörige Werte befinden.",
    "A.7.2": "Sicherheitsbereiche werden durch Zutrittskontrollen und gesicherte Zugangspunkte geschützt, auch Anlieferungs- und Ladezonen.",
    "A.7.3": "Die physische Sicherheit von Büros, Räumen und Einrichtungen wird geplant und umgesetzt.",
    "A.7.4": "Räumlichkeiten werden fortlaufend auf unbefugten physischen Zutritt überwacht (z. B. Einbruchmeldeanlage, Videoüberwachung, Wachdienst).",
    "A.7.5": "Schutz gegen physische und umgebungsbedingte Gefahren wie Feuer, Wasser, Naturereignisse und andere absichtliche oder unabsichtliche Einwirkungen auf die Infrastruktur wird geplant und umgesetzt.",
    "A.7.6": "Für das Arbeiten in Sicherheitsbereichen werden Schutzmaßnahmen festgelegt und umgesetzt.",
    "A.7.7": "Regeln für aufgeräumte Arbeitsplätze (Papier, Wechseldatenträger) und für gesperrte, leere Bildschirme werden festgelegt und durchgesetzt.",
    "A.7.8": "Geräte werden sicher aufgestellt und geschützt, um Umgebungsgefahren und unbefugten Zugriff zu verringern.",
    "A.7.9": "Werte, die sich außerhalb der Standorte der Organisation befinden, werden geschützt (z. B. mobile Geräte, ausgelagerte Technik).",
    "A.7.10": "Speichermedien werden über ihren Lebenszyklus – Beschaffung, Nutzung, Transport und Entsorgung – gemäß Klassifizierung und Handhabungsregeln verwaltet.",
    "A.7.11": "Informationsverarbeitende Einrichtungen werden vor Stromausfällen und anderen Störungen durch Ausfälle der Versorgung (Strom, Klima, Wasser, Telekommunikation) geschützt.",
    "A.7.12": "Strom- und Datenkabel werden vor Abhören, Störung und Beschädigung geschützt.",
    "A.7.13": "Geräte werden fachgerecht instand gehalten, damit Verfügbarkeit, Integrität und Vertraulichkeit der Informationen erhalten bleiben.",
    "A.7.14": "Vor Entsorgung oder Wiederverwendung von Geräten mit Speichermedien wird sichergestellt, dass sensible Daten und lizenzierte Software entfernt oder sicher überschrieben sind.",

    # ── Kapitel 8: technologische Maßnahmen ─────────────────────────────────────────────
    "A.8.1": "Informationen, die auf Endgeräten der Benutzer gespeichert, dort verarbeitet oder darüber erreichbar sind, werden geschützt (z. B. Geräteverwaltung, Verschlüsselung, Regeln für private Geräte).",
    "A.8.2": "Vergabe und Nutzung privilegierter Zugriffsrechte (Administratorrechte) werden eingeschränkt und gesteuert.",
    "A.8.3": "Der Zugriff auf Informationen und Systeme wird entsprechend den festgelegten Zugangsregeln technisch beschränkt.",
    "A.8.4": "Lese- und Schreibzugriff auf Quellcode, Entwicklungswerkzeuge und Softwarebibliotheken wird angemessen gesteuert.",
    "A.8.5": "Sichere Authentisierungsverfahren und -technik werden entsprechend den Zugangsbeschränkungen und Zugangsregeln eingesetzt (z. B. Mehr-Faktor-Authentisierung, sichere Anmeldeverfahren).",
    "A.8.6": "Die Nutzung von Ressourcen wird überwacht und an aktuelle und erwartete Kapazitätsanforderungen angepasst.",
    "A.8.7": "Schutz vor Schadsoftware wird umgesetzt und durch angemessene Sensibilisierung der Benutzer unterstützt.",
    "A.8.8": "Informationen über technische Schwachstellen der eingesetzten Systeme werden beschafft, die Gefährdung der Organisation wird bewertet und es werden geeignete Maßnahmen ergriffen (z. B. Patchen).",
    "A.8.9": "Konfigurationen von Hardware, Software, Diensten und Netzen, einschließlich Sicherheitskonfigurationen, werden festgelegt, dokumentiert, umgesetzt, überwacht und überprüft (Härtung, Standardkonfigurationen).",
    "A.8.10": "Informationen in Systemen, auf Geräten und anderen Speichermedien werden gelöscht, sobald sie nicht mehr benötigt werden.",
    "A.8.11": "Daten werden entsprechend den Zugangsregeln und rechtlichen Anforderungen maskiert, z. B. durch Pseudonymisierung oder Anonymisierung.",
    "A.8.12": "Maßnahmen gegen Datenabfluss (Data Leakage Prevention) werden auf Systeme, Netze und Geräte angewendet, die sensible Informationen verarbeiten, speichern oder übertragen.",
    "A.8.13": "Sicherungskopien von Informationen, Software und Systemen werden nach einer Backup-Richtlinie erstellt, gepflegt und regelmäßig auf Wiederherstellbarkeit getestet.",
    "A.8.14": "Informationsverarbeitende Einrichtungen werden mit so viel Redundanz ausgelegt, dass die Verfügbarkeitsanforderungen erfüllt werden.",
    "A.8.15": "Protokolle über Aktivitäten, Ausnahmen, Fehler und andere relevante Ereignisse werden erzeugt, gespeichert, geschützt und ausgewertet.",
    "A.8.16": "Netze, Systeme und Anwendungen werden auf auffälliges Verhalten überwacht; bei Anzeichen möglicher Sicherheitsvorfälle werden Maßnahmen ergriffen.",
    "A.8.17": "Die Uhren der informationsverarbeitenden Systeme werden mit festgelegten Zeitquellen synchronisiert.",
    "A.8.18": "Der Einsatz von Hilfsprogrammen, die System- und Anwendungskontrollen umgehen können, wird eingeschränkt und streng kontrolliert.",
    "A.8.19": "Verfahren und Maßnahmen steuern die sichere Installation von Software auf Systemen im Betrieb.",
    "A.8.20": "Netze und Netzkomponenten werden gesichert, verwaltet und gesteuert, um Informationen in Systemen und Anwendungen zu schützen.",
    "A.8.21": "Sicherheitsmechanismen, Dienstgüte und Anforderungen an Netzwerkdienste werden ermittelt, umgesetzt und überwacht, auch bei extern bezogenen Diensten.",
    "A.8.22": "Gruppen von Informationsdiensten, Benutzern und Systemen werden in den Netzen voneinander getrennt (Segmentierung).",
    "A.8.23": "Der Zugriff auf externe Websites wird gesteuert, um die Gefährdung durch schädliche Inhalte zu verringern.",
    "A.8.24": "Regeln für den wirksamen Einsatz von Kryptografie einschließlich der Verwaltung kryptografischer Schlüssel werden festgelegt und umgesetzt.",
    "A.8.25": "Regeln für die sichere Entwicklung von Software und Systemen werden festgelegt und über den gesamten Entwicklungslebenszyklus angewendet.",
    "A.8.26": "Sicherheitsanforderungen werden bei Entwicklung oder Beschaffung von Anwendungen ermittelt, festgelegt und freigegeben.",
    "A.8.27": "Grundsätze für die Konstruktion sicherer Systeme (Security by Design, sichere Architektur) werden festgelegt, dokumentiert, gepflegt und bei allen Entwicklungsvorhaben angewendet.",
    "A.8.28": "Bei der Softwareentwicklung werden Grundsätze sicherer Programmierung angewendet.",
    "A.8.29": "Verfahren für Sicherheitstests werden im Entwicklungslebenszyklus festgelegt und umgesetzt, einschließlich Abnahmetests.",
    "A.8.30": "Die Organisation lenkt, überwacht und überprüft Tätigkeiten der ausgelagerten Systementwicklung.",
    "A.8.31": "Entwicklungs-, Test- und Produktivumgebungen werden voneinander getrennt und gesichert.",
    "A.8.32": "Änderungen an informationsverarbeitenden Einrichtungen und Systemen unterliegen einem geregelten Änderungsmanagement.",
    "A.8.33": "Testdaten werden sorgfältig ausgewählt, geschützt und verwaltet; produktive oder personenbezogene Daten werden in Tests nur kontrolliert verwendet.",
    "A.8.34": "Audit-Tests und andere Prüfungen an Systemen im Betrieb werden zwischen Prüfer und zuständiger Leitung geplant und abgestimmt, damit der Betrieb nicht beeinträchtigt wird.",
}

__all__ = ["BESCHREIBUNG_DE"]
