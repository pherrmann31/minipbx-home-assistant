# MiniPBX for Home Assistant

MiniPBX for Home Assistant zeigt den Status lokaler MiniPBX-Telefonanlagen an. Die Integration liest pro Anlage alle 30 Sekunden einen gemeinsamen Status per HTTPS und erstellt in Home Assistant je ein Gerät. Ab MiniPBX `v0.1.2` kommen Detailwerte hinzu. Mit einem separaten, optionalen Schlüssel kann Home Assistant außerdem interne Anrufe starten.

Domain `minipbx` · Mindestversion Home Assistant `2026.10.4`

## Mit HACS installieren

1. Öffne in Home Assistant **HACS → ⋮ → Benutzerdefinierte Repositories**.
2. Füge `https://github.com/pherrmann31/minipbx-home-assistant` mit der Kategorie **Integration** hinzu.
3. Öffne **MiniPBX for Home Assistant**, wähle **Herunterladen** und starte Home Assistant neu.
4. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **MiniPBX for Home Assistant**. Fahre mit der Anleitung zur Einrichtung weiter unten fort.

### Bestehende Installation aktualisieren

1. Öffne in HACS **MiniPBX for Home Assistant** und lade das Update auf Integrationsversion **0.2.0** herunter, sobald es angeboten wird.
2. Starte Home Assistant neu. Deine vorhandenen Einträge, Leseschlüssel, Stammzertifikate und Entitäts-IDs werden weiterverwendet.
3. Für Detailwerte und Anrufstarts braucht die Telefonanlage **MiniPBX v0.1.2** oder eine kompatible neuere Version. Falls du die Telefonanlage aktualisierst, nachdem Home Assistant schon auf die ältere API zurückgefallen ist, lade den betroffenen Eintrag unter **Einstellungen → Geräte & Dienste → MiniPBX → ⋮ → Neu laden** neu.
4. Wenn du Anrufe starten möchtest, richte den separaten Schlüssel wie unten beschrieben ein.

## Lokal installieren

1. Kopiere den Ordner `custom_components/minipbx/` aus dem Archiv in das Home-Assistant-Konfigurationsverzeichnis, sodass `<config>/custom_components/minipbx/manifest.json` existiert.
2. Starte Home Assistant neu. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **MiniPBX for Home Assistant**.
3. Richte eine Anlage nach der folgenden Anleitung ein. Die Integration benötigt weder einen YAML-Eintrag noch ein Hilfsskript in Home Assistant.

## Eine oder mehrere Anlagen einrichten

1. Stelle für jede Anlage einen eigenen DNS-Namen bereit, der aus Home Assistant auf die Anlagen-IPv4-Adresse auflöst. Zum Beispiel `pbx-a.example.test` → `192.0.2.10` und `pbx-b.example.test` → `192.0.2.20`. Die DNS-Namen müssen im jeweiligen Serverzertifikat als DNS-SAN eingetragen sein. Bei Eingabe einer IP-Adresse muss das Zertifikat diese IP als IP-SAN enthalten.
2. Prüfe, dass Home Assistant beide Anlagen über TCP 443 oder den verwendeten HTTPS-Port erreicht. Bei gerouteten Netzen zählt die **Quell-IPv4-Adresse, die MiniPBX sieht**, gegebenenfalls nach NAT.
3. Öffne in jeder Anlage **Anlage → Home Assistant**, hinterlege die dort sichtbare Home-Assistant-Quell-IPv4 und erstelle einen eigenen Zugriffsschlüssel. MiniPBX zeigt ihn einmal an. Erneuere einen Schlüssel, wenn du ihn ersetzen willst. Der bisherige Schlüssel wird dadurch ungültig.
4. Gib in Home Assistant den Anlagennamen, die HTTPS-Basisadresse (z. B. `https://pbx-a.example.test`) und den zugehörigen **Leseschlüssel** ein. Bei abweichendem HTTPS-Port hänge ihn an die Adresse an. Der API-Pfad wird automatisch ergänzt.
5. Lade bei einer lokalen CA ihr **öffentliches Stammzertifikat** im Dateifeld hoch. Es wird als PEM oder als DER gelesen, etwa aus einer `.cer`-Datei. Serverzertifikat und Zwischenzertifikate kommen vom HTTPS-Server. Private Schlüssel bleiben auf dem Server bzw. bei der CA. Bei leerem Dateifeld prüft der Client gegen die Standard-Vertrauensanker der Python-Laufzeit. Wiederhole die Einrichtung mit den Daten der zweiten Anlage.

Mit einer lokalen CA vertraut der Client für diese Verbindung ausschließlich dem hochgeladenen Stammzertifikat. TLS prüft die Kette, Gültigkeit und den SAN des eingegebenen DNS-Namens bzw. der IP. Der globale Vertrauensspeicher bleibt unverändert. HTTPS-Weiterleitungen werden abgelehnt.

### Zugangsdaten ändern

Öffne beim Integrationseintrag **⋮ → Neu konfigurieren**. Du kannst den Namen, die HTTPS-Adresse, den Schlüssel und das öffentliche Stammzertifikat ändern. Bei unveränderter Adresse behält ein leeres Schlüsselfeld den bisherigen Schlüssel. Eine neue HTTPS-Adresse erfordert die Eingabe ihres Schlüssels. Das Dateifeld ersetzt die bisherige CA, die Auswahl zum Entfernen wechselt zurück zu den Standard-Vertrauensankern. Home Assistant übernimmt die Änderung erst nach erfolgreicher Statusabfrage. Lade eine neue CA-Datei nach einer fehlgeschlagenen Prüfung erneut hoch.

Bei HTTP 401 bietet Home Assistant außerdem eine Reparatur zum Erneuern des Schlüssels an. Prüfe dafür zuerst die IPv4-Freigabe in MiniPBX. Verwende **Neu konfigurieren**, wenn du zugleich die CA oder Adresse ändern musst.

Home Assistant speichert die Schlüssel in seinem Konfigurationseintrag. Schütze den Konfigurationsordner und Backups entsprechend. Die Diagnose der Integration enthält nur Informationen zum letzten Abruf, Intervall und zur Verwendung einer eigenen CA.

## Entitäten und Ausfälle

| Anzeige | Inhalt |
| --- | --- |
| Verfügbarkeit | Ein, wenn der Abruf erfolgreich war und MiniPBX `online: true` meldet. Bei fehlgeschlagenem Abruf oder `online: false` aus. |
| Aktive Anrufe, wartende Anrufe | Die beiden aktuellen Zähler aus MiniPBX. |
| Registrierte, konfigurierte Nebenstellen | SIP-Kontakte bzw. alle eingerichteten Nebenstellen. |
| Registrierte, konfigurierte Telekom-Rufnummern | Registrierte bzw. für die Telekom-Registrierung konfigurierte Rufnummern, wie von MiniPBX gemeldet. |
| Aktive SIP-Kanäle | Anzahl aktiver Kanäle. Dazu können auch klingelnde oder wartende Verbindungen zählen. |
| Verarbeitete Anrufe seit Asterisk-Start | Anrufzähler von Asterisk. Ein Neustart von Asterisk setzt den Zähler zurück. |
| Wartende Anrufe je Warteschlange | Eigener Sensor pro Warteschlangen-ID mit dem Namen der Warteschlange als Attribut. |
| Nebenstelle | Der Registrierungszustand bleibt der Status der bestehenden Entität. `available` bedeutet erreichbar, `registered` bedeutet SIP-Kontakt mit unbestätigter Erreichbarkeit, `offline` bedeutet kein SIP-Kontakt. Anzeigename und aktive SIP-Kanäle stehen bei MiniPBX v0.1.2 in den Attributen. |

Beim ersten Abruf fragt die Integration den Detail-Endpunkt ab. Antwortet eine ältere MiniPBX mit HTTP 404, verwendet die Integration bis zum nächsten Laden dieses Eintrags den bisherigen Status-Endpunkt. Die dafür verfügbaren Zähler und Nebenstellen funktionieren weiter.

Bei einem fehlgeschlagenen Abruf oder `online: false` sind die Zähler und Nebenstellenstatus **nicht verfügbar**. Ein fehlender Detailzähler ist ebenfalls **nicht verfügbar**. Der Kanalwert einer Nebenstelle kann im Attribut fehlen oder leer sein. Eine echte Null ist nur in einer gültigen Antwort sichtbar. Neue Nebenstellen und Warteschlangen erscheinen automatisch. Entitäten für bereits bekannte, inzwischen entfernte Nebenstellen und Warteschlangen bleiben mit dem Zustand **nicht verfügbar** im Register.

| Fehler | Prüfung |
| --- | --- |
| HTTP 401 | Zugriffsschlüssel und aus Sicht der jeweiligen Anlage sichtbare HA-Quell-IPv4. |
| HTTP 503 | Asterisk- und Anlagenstatus in MiniPBX. Home Assistant versucht den Abruf erneut. |
| HTTPS-Prüfung | DNS- oder IP-SAN, Gültigkeitszeitraum, Server-Zertifikatskette und ausgewähltes Stammzertifikat. |
| Anlage nicht erreichbar | DNS aus Sicht von Home Assistant, Netzroute, Firewall und HTTPS-Port. |

## Interne Anrufe starten

1. Öffne in MiniPBX **Anlage → Home Assistant → Interne Anrufe starten**. Gib die von MiniPBX gesehene Home-Assistant-Quell-IPv4 an und wähle die erlaubte **Startnebenstelle**. Erzeuge dort den separaten **Anrufschlüssel**.
2. Öffne in Home Assistant den zugehörigen MiniPBX-Eintrag unter **Einstellungen → Geräte & Dienste → ⋮ → Neu konfigurieren**. Trage den Anrufschlüssel in das gleichnamige Feld ein und speichere. Der vorhandene Leseschlüssel bleibt bei gleicher Adresse erhalten, wenn du sein Feld leer lässt. Beim Speichern wird nur der Lesezugriff geprüft.
3. Öffne **Entwicklerwerkzeuge → Aktionen**, wähle **MiniPBX: Internen Anruf starten** und wähle die Anlage und deren **Zielnebenstelle**. Beide Telefone müssen registriert und frei sein. Beim Ausführen klingelt zuerst die Startnebenstelle. Nach dem Abheben wählt MiniPBX das interne Ziel.

Im YAML-Modus kannst du die Zielnebenstelle als Zeichenfolge angeben. Wähle die Anlage zuerst im Formular aus und wechsle dann in den YAML-Modus, um ihre tatsächliche `config_entry`-ID zu übernehmen. Hier ist ein fiktives Beispiel.

```yaml
action: minipbx.start_call
data:
  config_entry: "01EXAMPLE000000000000000000"
  target_extension: "21"
```

In einer Automation kannst du optional `response_variable: minipbx_call` ergänzen. Die Antwort `submitted` bestätigt die Übergabe an Asterisk. Ob das Telefon klingelt oder der Anruf verbunden wurde, prüfst du am Telefon.

| Meldung | Was du prüfst |
| --- | --- |
| Schlüssel oder Quell-IPv4 abgewiesen | Der Anrufschlüssel der ausgewählten Anlage und die für ihn eingetragene Quell-IPv4. |
| Nebenstelle besetzt oder nicht angemeldet | Anmeldung und Belegung von Start- und Zielnebenstelle. |
| Anrufstart zu früh | Mindestens 30 Sekunden zwischen neuen Anrufstarts warten. |
| Übergabe unklar oder Zeitüberschreitung | Home Assistant wiederholt den Auftrag nicht. Prüfe das Starttelefon, bevor du bewusst einen neuen Versuch auslöst. |

[MiniPBX-API v0.1.2](https://github.com/pherrmann31/minipbx/blob/v0.1.2/docs/api.md)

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
