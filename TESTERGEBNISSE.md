# Prüfergebnisse

## Integrationsversion 0.2.0 mit MiniPBX-API v0.1.2

Am 3. Dezember 2026 unter Windows mit Python 3.14.10 geprüft. Die vollständige Suite mit **Home Assistant Core 2026.10.4** ergab **67 bestandene Tests** und **94 % Zeilenabdeckung** der Integration. Ruff-Prüfung und Formatprüfung bestanden ebenfalls.

```text
python tests/run_on_windows.py -q --cov=custom_components.minipbx --cov-report=term-missing --tb=short
67 passed in 7.28s
TOTAL 509 statements, 28 missed, 94%
```

| Bereich | Geprüft |
| --- | --- |
| Gemeinsamer Abruf | `/details` liefert die Detailwerte und die bisherigen Zähler aus derselben Antwort. Nur HTTP 404 aktiviert den Rückfall auf die alte API. HTTP 401, 503 und fehlerhafte Detailantworten lösen keinen Rückfall aus. |
| Sensoren und Update | Bestehende Entitäts-IDs blieben beim erneuten Laden erhalten. Warteschlangen, Nebenstellenattribute und Zähler wurden zugeordnet. Null blieb als echter Messwert erhalten, während fehlende Werte und Messwerte nach einem Abruffehler als nicht verfügbar erschienen. |
| Anrufschlüssel | Einrichten, Behalten, Entfernen und Wechsel der Anlagenadresse geprüft. Der Leseschlüssel bleibt für Statusabfragen zuständig, und ein Anruf-401 löste keine Reparatur des Leseschlüssels aus. |
| Anrufaktion | Auswahl in Home Assistant, Zuordnung zur richtigen Anlage, Zurückweisen von Entitäten einer anderen Anlage, POST-Header und Nutzdaten, unterschiedliche IDs für bewusst neu gestartete Anrufe und Antwortdaten bei `submitted` geprüft. |
| Anruffehler | HTTP 401, 403, 404, 409, 422, 429, 503 und 500 simuliert. Bei `uncertain` oder Timeout wurde genau eine Anforderung beobachtet. Falsche CA wurde vor der Übertragung des Anrufschlüssels abgewiesen. |
| Redigierung | Lese- und Anrufschlüssel fehlten in getesteten Fehlermeldungen, Logs und Diagnoseausgabe. |

Die Testserver liefen mit kurzlebigen Zertifikaten auf der Loopback-Schnittstelle. Alle Antworten des Anruf-Endpunkts waren simuliert. Die Tests haben weder MiniPBX-Produktivsysteme noch echte Telefone angesprochen.

Mit **Home Assistant Core 2026.12.0** bestanden zusätzlich **61 API- und Pakettests** in 3,83 Sekunden. Der Lauf nutzte die mit der Windows-Testumgebung kompatible Version von `ciso8601` und meldete drei Warnungen aus pytest und dem Core-HTTP-Modul. Die vollständigen HA-Szenarien wurden mit Core 2026.10.4 ausgeführt.

Nach Veröffentlichung bleiben der HACS-Download und die Anzeige des neuen Aktionsformulars in der Zielinstallation zu prüfen. Für den ersten Praxistest zwei freie interne Telefone verwenden und kontrollieren, dass die Startnebenstelle zuerst klingelt. Anschließend die echten Zähler mit MiniPBX vergleichen. [API-Referenz MiniPBX v0.1.2](https://github.com/pherrmann31/minipbx/blob/v0.1.2/docs/api.md)

## Frühere Prüfergebnisse für Integrationsversion 0.1.0

### Home Assistant Core 2026.10.4

**40 bestanden**, Python 3.14.10, pytest 9.0.3 und aiohttp 3.14.5 unter Windows. Die Zeilenabdeckung der Integration betrug **95 %** (331 von 349 ausführbaren Zeilen). Der mitgelieferte Windows-Teststarter ergänzt ausschließlich die Testumgebung für zwei POSIX-Imports des Core-Starters und die lokale TCP-Ereignisschleife. Home Assistant Core, HTTP-Upload, Coordinator und TLS liefen aus den installierten Bibliotheken.

```text
python tests/run_on_windows.py -q --cov=custom_components.minipbx --cov-report=term-missing --tb=short
40 passed in 5.01s
TOTAL 349 statements, 18 missed, 95%
```

Die HTTP- und TLS-Tests verwendeten echte HTTPS-Server auf der Loopback-Schnittstelle mit zur Laufzeit erzeugten unabhängigen CAs. Temporäre Zertifikate und Schlüssel gehören ausschließlich zu den Testläufen.

| Geprüft | Ergebnis |
| --- | --- |
| HTTPS mit dem richtigen Stammzertifikat in PEM und DER | Erfolgreicher GET. Die erwarteten Werte einschließlich einer echten Null und aller drei Nebenstellenzustände wurden gelesen. |
| Falsche CA, Standard-Vertrauensanker ohne lokale Test-CA, falscher Hostname mit passendem Common Name und abgelaufenes Serverzertifikat | TLS brach in allen vier Fällen vor einer HTTP-Anfrage ab. Der Testserver erhielt keinen Bearer-Schlüssel. |
| HTTP 401, 503 und 500, Verbindungsablehnung, Weiterleitung | Erwartete Fehlerzuordnung. Eine Weiterleitung wurde abgelehnt und das Weiterleitungsziel erhielt keine Anfrage. |
| Fehlerhafte oder fehlende Werte, ungeeignete Adressen und Zertifikatsdaten | Vom Client abgelehnt. |
| Zwei parallele Anlagen | Getrennte Zertifikate, Schlüssel, Coordinator, Geräte und Entitäten. Pro Anlage nur ein Abruf pro Intervall. |
| Ausfall und Wiederkehr in HA | Bei HTTP 503 war die erste Anlage aus und ihre Messwerte nicht verfügbar. Die zweite Anlage blieb online. Nach Wiederkehr wurden aktuelle Werte und neu gemeldete Nebenstellen angezeigt. Bei 503 im ersten Abruf plante HA einen erneuten Einrichtungsversuch ein. |
| Konfiguration in HA | Multipart-Upload über die echte HA-Datei-API, DER bei der Einrichtung, PEM beim Neu-Konfigurieren, Duplikatprüfung, Reparatur nach 401, Änderung von Adresse und CA mit stabilen Geräte- und Entitäts-IDs. |
| Diagnose und Paketstruktur | Diagnose über die HTTP-API mit begrenzten Feldern. HACS-Metadaten, Markenbilder und deutsche sowie englische Übersetzungen lokal geprüft. |

Die Teilmenge für API und Paket lief zusätzlich mit `python -m pytest -p no:homeassistant -q tests/test_api.py tests/test_package.py`. **37 bestanden**, mit einer Deprecation-Warnung aus dem Home-Assistant-HTTP-Modul. `python -m ruff check` und `python -m ruff format --check` liefen erfolgreich.

### Zusatzprüfung mit Home Assistant Core 2026.12.0

**37 API- und Pakettests bestanden** in 2,67 Sekunden. Für diesen Lauf unter Windows wurde `ciso8601` 2.3.3 aus der Basisumgebung geladen, da das mit Core 2026.12.0 installierte Windows-Modul beim DLL-Import scheiterte. Es gab drei Warnungen aus pytest und dem Core-HTTP-Modul. Die vollständige HA-Suite lief nur mit 2026.10.4. Gegen 2026.12.0 scheiterte das auf 2026.10.4 festgelegte Testwerkzeug beim Import eines geänderten Core-Logger-Helfers, bevor es HA-Szenarien ausführen konnte.

### Dokumentationsabgleich

Geprüft wurden der Config Flow, Reconfigure und Reauth, die Datenaktualisierung und Diagnose, der Datei-Selector und die lokal ausgelieferten Markenbilder. Für HACS wurden die Struktur eines Integrations-Repositorys, die Pflichtfelder im Manifest, die Mindestversion in `hacs.json`, die Anforderungen an ein GitHub-Repository und die Installation aus einem benutzerdefinierten Repository abgeglichen. Das MiniPBX-LXC-Quellarchiv diente als Referenz für den API-Vertrag und das Anlagenskript.

[HA Config Flow](https://contributors.home-assistant.io/core/integrations/config-flow/) · [Reauth und Reconfigure](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/) · [Datenabruf](https://contributors.home-assistant.io/core/integrations/fetching-data/) · [Diagnostik](https://contributors.home-assistant.io/core/integrations/diagnostics/) · [Datei-Selector](https://www.home-assistant.io/docs/blueprint/selectors/#file-selector) · [Markenbilder](https://contributors.home-assistant.io/core/integrations/brands/) · [HACS-Integrationen](https://www.hacs.xyz/docs/publish/integration/) · [HACS-Repositoryanforderungen](https://www.hacs.xyz/docs/publish/start/) · [HACS Custom Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/)

### Offene Praxisprüfungen zum ersten Release

- Zielinstallation in Home Assistant OS oder Container. Im Browser die deutschen und englischen Dialoge, sichtbare Markenbilder, PEM-/DER-Auswahl und die Anzeige der Reparatur prüfen.
- Vor Ort DNS, Routing, TCP-Port, Server-SAN, Zertifikatskette und die von jeder Anlage beobachtete Home-Assistant-Quell-IPv4 prüfen. Die getrennte Zuordnung der realen Anlagen steht außerhalb des Repositorys.
- Beide realen Anlagen mit eigenen Schlüsseln parallel einrichten. Zähler bei einem realen Gespräch, einem Anruf in der Warteschlange und den Telekom-Registrierungen mit MiniPBX vergleichen. Ausfall und Erholung einer Anlage testen, während die andere weiter aktualisiert wird.
- HACS-Download und Auswahl der ersten Release-Version nach Freigabe und Veröffentlichung prüfen. Bis dahin steht der manuelle Installationsweg zur Verfügung.
