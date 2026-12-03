# Prüfbericht vom 3. Dezember 2026

## Home Assistant Core 2026.10.4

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

## Zusatzprüfung mit Home Assistant Core 2026.12.0

**37 API- und Pakettests bestanden** in 2,67 Sekunden. Für diesen Lauf unter Windows wurde `ciso8601` 2.3.3 aus der Basisumgebung geladen, da das mit Core 2026.12.0 installierte Windows-Modul beim DLL-Import scheiterte. Es gab drei Warnungen aus pytest und dem Core-HTTP-Modul. Die vollständige HA-Suite lief nur mit 2026.10.4. Gegen 2026.12.0 scheiterte das auf 2026.10.4 festgelegte Testwerkzeug beim Import eines geänderten Core-Logger-Helfers, bevor es HA-Szenarien ausführen konnte.

## Dokumentationsabgleich

Geprüft wurden der Config Flow, Reconfigure und Reauth, die Datenaktualisierung und Diagnose, der Datei-Selector und die lokal ausgelieferten Markenbilder. Für HACS wurden die Struktur eines Integrations-Repositorys, die Pflichtfelder im Manifest, die Mindestversion in `hacs.json`, die Anforderungen an ein GitHub-Repository und die Installation aus einem benutzerdefinierten Repository abgeglichen. Der GitHub-Owner ist ein Platzhalter und wird vor Veröffentlichung gesetzt. Das beigefügte LXC-Archiv diente als Referenz für den API-Vertrag und das Anlagenskript.

[HA Config Flow](https://contributors.home-assistant.io/core/integrations/config-flow/) · [Reauth und Reconfigure](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/) · [Datenabruf](https://contributors.home-assistant.io/core/integrations/fetching-data/) · [Diagnostik](https://contributors.home-assistant.io/core/integrations/diagnostics/) · [Datei-Selector](https://www.home-assistant.io/docs/blueprint/selectors/#file-selector) · [Markenbilder](https://contributors.home-assistant.io/core/integrations/brands/) · [HACS-Integrationen](https://www.hacs.xyz/docs/publish/integration/) · [HACS-Repositoryanforderungen](https://www.hacs.xyz/docs/publish/start/) · [HACS Custom Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/)

## Offene Praxisprüfungen

- Zielinstallation in Home Assistant OS oder Container. Im Browser die deutschen und englischen Dialoge, sichtbare Markenbilder, PEM-/DER-Auswahl und die Anzeige der Reparatur prüfen.
- Vor Ort DNS, Routing, TCP-Port, Server-SAN, Zertifikatskette und die von jeder Anlage beobachtete Home-Assistant-Quell-IPv4 prüfen. Die getrennte Zuordnung der realen Anlagen steht außerhalb des Repositorys.
- Beide realen Anlagen mit eigenen Schlüsseln parallel einrichten. Zähler bei einem realen Gespräch, einem Anruf in der Warteschlange und den Telekom-Registrierungen mit MiniPBX vergleichen. Ausfall und Erholung einer Anlage testen, während die andere weiter aktualisiert wird.
- HACS-Download und Auswahl der ersten Release-Version nach Freigabe und Veröffentlichung prüfen. Bis dahin steht der manuelle Installationsweg zur Verfügung.
