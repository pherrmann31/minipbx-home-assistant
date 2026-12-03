# MiniPBX for Home Assistant

MiniPBX for Home Assistant zeigt den Status lokaler MiniPBX-Telefonanlagen an. Die Integration liest pro Anlage alle 30 Sekunden einen gemeinsamen Status per HTTPS und erstellt in Home Assistant je ein Gerät. Sie unterstützt mehrere Anlagen und zeigt Dialoge und Entitäten auf Deutsch und Englisch an.

Domain `minipbx` · Mindestversion Home Assistant `2026.10.4`

## Mit HACS installieren

1. Öffne in Home Assistant **HACS → ⋮ → Benutzerdefinierte Repositories**.
2. Füge `https://github.com/pherrmann31/minipbx-home-assistant` mit der Kategorie **Integration** hinzu.
3. Öffne **MiniPBX for Home Assistant**, wähle **Herunterladen** und starte Home Assistant neu.
4. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **MiniPBX for Home Assistant**. Fahre mit der Anleitung zur Einrichtung weiter unten fort.

## Lokal installieren

1. Kopiere den Ordner `custom_components/minipbx/` aus dem Archiv in das Home-Assistant-Konfigurationsverzeichnis, sodass `<config>/custom_components/minipbx/manifest.json` existiert.
2. Starte Home Assistant neu. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **MiniPBX for Home Assistant**.
3. Richte eine Anlage nach der folgenden Anleitung ein. Die Integration benötigt weder einen YAML-Eintrag noch ein Hilfsskript in Home Assistant.

## Eine oder mehrere Anlagen einrichten

1. Stelle für jede Anlage einen eigenen DNS-Namen bereit, der aus Home Assistant auf die Anlagen-IPv4-Adresse auflöst. Zum Beispiel `pbx-a.example.test` → `192.0.2.10` und `pbx-b.example.test` → `192.0.2.20`. Die DNS-Namen müssen im jeweiligen Serverzertifikat als DNS-SAN eingetragen sein. Bei Eingabe einer IP-Adresse muss das Zertifikat diese IP als IP-SAN enthalten.
2. Prüfe, dass Home Assistant beide Anlagen über TCP 443 oder den verwendeten HTTPS-Port erreicht. Bei gerouteten Netzen zählt die **Quell-IPv4-Adresse, die MiniPBX sieht**, gegebenenfalls nach NAT.
3. Öffne in jeder Anlage **Anlage → Home Assistant**, hinterlege die dort sichtbare Home-Assistant-Quell-IPv4 und erstelle einen eigenen Zugriffsschlüssel. MiniPBX zeigt ihn einmal an. Erneuere einen Schlüssel, wenn du ihn ersetzen willst. Der bisherige Schlüssel wird dadurch ungültig.
4. Gib in Home Assistant den Anlagennamen, die HTTPS-Basisadresse (z. B. `https://pbx-a.example.test`) und den zugehörigen Schlüssel ein. Bei abweichendem HTTPS-Port hänge ihn an die Adresse an. Der API-Pfad wird automatisch ergänzt.
5. Lade bei einer lokalen CA ihr **öffentliches Stammzertifikat** im Dateifeld hoch. Es wird als PEM oder als DER gelesen, etwa aus einer `.cer`-Datei. Serverzertifikat und Zwischenzertifikate kommen vom HTTPS-Server. Private Schlüssel bleiben auf dem Server bzw. bei der CA. Bei leerem Dateifeld prüft der Client gegen die Standard-Vertrauensanker der Python-Laufzeit. Wiederhole die Einrichtung mit den Daten der zweiten Anlage.

Mit einer lokalen CA vertraut der Client für diese Verbindung ausschließlich dem hochgeladenen Stammzertifikat. TLS prüft die Kette, Gültigkeit und den SAN des eingegebenen DNS-Namens bzw. der IP. Der globale Vertrauensspeicher bleibt unverändert. HTTPS-Weiterleitungen werden abgelehnt.

### Zugangsdaten ändern

Öffne beim Integrationseintrag **⋮ → Neu konfigurieren**. Du kannst den Namen, die HTTPS-Adresse, den Schlüssel und das öffentliche Stammzertifikat ändern. Bei unveränderter Adresse behält ein leeres Schlüsselfeld den bisherigen Schlüssel. Eine neue HTTPS-Adresse erfordert die Eingabe ihres Schlüssels. Das Dateifeld ersetzt die bisherige CA, die Auswahl zum Entfernen wechselt zurück zu den Standard-Vertrauensankern. Home Assistant übernimmt die Änderung erst nach erfolgreicher Statusabfrage. Lade eine neue CA-Datei nach einer fehlgeschlagenen Prüfung erneut hoch.

Bei HTTP 401 bietet Home Assistant außerdem eine Reparatur zum Erneuern des Schlüssels an. Prüfe dafür zuerst die IPv4-Freigabe in MiniPBX. Verwende **Neu konfigurieren**, wenn du zugleich die CA oder Adresse ändern musst.

Home Assistant speichert den Zugriffsschlüssel in seinem Konfigurationseintrag. Schütze den Konfigurationsordner und Backups entsprechend. Die Diagnose der Integration enthält nur Informationen zum letzten Abruf, Intervall und zur Verwendung einer eigenen CA.

## Entitäten und Ausfälle

| Anzeige | Inhalt |
| --- | --- |
| Verfügbarkeit | Ein, wenn der Abruf erfolgreich war und MiniPBX `online: true` meldet. Bei fehlgeschlagenem Abruf oder `online: false` aus. |
| Aktive Anrufe, wartende Anrufe | Die beiden aktuellen Zähler aus MiniPBX. |
| Registrierte, konfigurierte Nebenstellen | SIP-Kontakte bzw. alle eingerichteten Nebenstellen. |
| Registrierte, konfigurierte Telekom-Rufnummern | Registrierte bzw. für die Telekom-Registrierung konfigurierte Rufnummern, wie von MiniPBX gemeldet. |
| Nebenstelle | `available` (erreichbar), `registered` (SIP-Kontakt vorhanden, Erreichbarkeit unbestätigt), `offline` (kein SIP-Kontakt). |

Bei einem fehlgeschlagenen Abruf oder `online: false` sind die Zähler und Nebenstellenstatus **nicht verfügbar**. Eine echte Null ist nur in einem gültigen Online-Status sichtbar. Neue Nebenstellen erscheinen automatisch. Wird eine bereits angelegte Nebenstelle im Online-Status nicht mehr gemeldet, bleibt ihre Entität mit dem Zustand **nicht verfügbar** im Register.

| Fehler | Prüfung |
| --- | --- |
| HTTP 401 | Zugriffsschlüssel und aus Sicht der jeweiligen Anlage sichtbare HA-Quell-IPv4. |
| HTTP 503 | Asterisk- und Anlagenstatus in MiniPBX. Home Assistant versucht den Abruf erneut. |
| HTTPS-Prüfung | DNS- oder IP-SAN, Gültigkeitszeitraum, Server-Zertifikatskette und ausgewähltes Stammzertifikat. |
| Anlage nicht erreichbar | DNS aus Sicht von Home Assistant, Netzroute, Firewall und HTTPS-Port. |

## Entwicklung

Auf Linux mit Python 3.14 ab 3.14.2 im Repository ausführen.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m ruff check
python -m ruff format --check
python -m pytest -q
```

Unter Windows kannst du nach Installation derselben Testabhängigkeiten `python tests/run_on_windows.py -q` verwenden. Der Teststarter gleicht Unterschiede beim Import des Home-Assistant-Testwerkzeugs und bei der lokalen Ereignisschleife aus.

Die Tests verwenden kurzlebige Testzertifikate und lokale HTTPS-Server. Details stehen in [Prüfergebnisse](TESTERGEBNISSE.md). Die Veröffentlichung ist in [Release-Anleitung](RELEASE.md) beschrieben.

[Home Assistant Config Flow](https://contributors.home-assistant.io/core/integrations/config-flow/) · [Datenabruf](https://contributors.home-assistant.io/core/integrations/fetching-data/) · [HACS-Anforderungen für Integrationen](https://hacs.xyz/docs/publish/integration/)
