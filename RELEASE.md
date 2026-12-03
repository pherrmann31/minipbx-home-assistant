# Erster Release auf GitHub und Installation über HACS

## Vor Veröffentlichung

Die lokale Lieferung enthält `main`, den Tag `v0.1.0` und ein Quellarchiv. Für HACS braucht das Projekt ein öffentlich lesbares GitHub-Repository. Bis zur Freigabe kannst du den Ordner `custom_components/minipbx/` wie im [README](README.md) manuell installieren. [HACS und private Repositories](https://www.hacs.xyz/docs/faq/private_repositories/)

1. Ersetze in `custom_components/minipbx/manifest.json` `EXAMPLE-OWNER` in `documentation` und `issue_tracker` durch den tatsächlichen GitHub-Owner. Trage unter `codeowners` die GitHub-Handles der zuständigen Personen ein, sobald sie feststehen. Prüfe, dass die Versionsnummer im Manifest zur geplanten Veröffentlichung passt.
2. Führe die Tests und Formatprüfungen aus dem README aus. Prüfe die Änderungen vor dem Commit. Halte die Konfiguration der realen Anlagen außerhalb des Repositorys.
3. Committe die Veröffentlichungsdaten. Wenn der mitgelieferte Tag noch ausschließlich lokal existiert, setze ihn auf den geprüften Release-Commit.

```sh
git status --short
git diff --check
git add custom_components/minipbx/manifest.json
git commit -m "Set repository metadata for the first release"
git tag -fa v0.1.0 -m "MiniPBX for Home Assistant 0.1.0"
git show --no-patch v0.1.0
```

## Nach ausdrücklicher Freigabe

1. Erstelle auf GitHub ein leeres öffentliches Repository `minipbx-home-assistant`. Gib ihm eine Kurzbeschreibung wie „Lokale MiniPBX-Statusintegration für Home Assistant“ und die Themen `home-assistant`, `hacs` und `minipbx`. Aktiviere Issues. Verwende `main` als Standardbranch.
2. Ergänze die freigegebene GitHub-Adresse und übertrage Branch und Tag. `EXAMPLE-OWNER` steht hier für den tatsächlichen GitHub-Owner.

```sh
git remote add origin https://github.com/EXAMPLE-OWNER/minipbx-home-assistant.git
git push -u origin main
git push origin v0.1.0
```

3. Öffne auf GitHub **Releases → Draft a new release**, wähle den vorhandenen Tag `v0.1.0`, setze den Titel **MiniPBX for Home Assistant 0.1.0** und veröffentliche ihn als regulären Release. HACS kann die Dateien aus dem Tag laden. Die Version ist als normales Integrations-Repository eingerichtet und benötigt kein separat angehängtes Installations-ZIP.

Vorschlag für die Release-Notizen

> Erste Version der lokalen MiniPBX-Integration. Sie zeigt Anlagenverfügbarkeit, Anrufzähler, Nebenstellenstatus und Telekom-Registrierungen an. Unterstützt mehrere Anlagen, verifizierte HTTPS-Verbindungen mit optionaler lokaler CA und das Ändern der Zugangsdaten in Home Assistant. Erfordert Home Assistant 2026.10.4 oder neuer.

## Über HACS installieren und abnehmen

1. Öffne **HACS → ⋮ → Benutzerdefinierte Repositories**. Füge die GitHub-Adresse des Repositorys hinzu und wähle als Kategorie **Integration**.
2. Öffne **MiniPBX for Home Assistant**, wähle **Herunterladen** und bei Bedarf die Version `v0.1.0`. Starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und richte die beiden Anlagen separat ein. Bei einer vorausgehenden manuellen Installation verwende denselben Integrationsordner und prüfe die bestehenden Einträge nach dem Neustart.
4. Prüfe Download, Logo, Version, Entitäten, Datei-Upload und Schlüsselwechsel in der Zielinstallation. Die Anbindung der realen Anlagen ist in der separat gelieferten Zuordnung beschrieben.

[HACS-Repositoryanforderungen](https://www.hacs.xyz/docs/publish/start/) · [Integrationsanforderungen](https://www.hacs.xyz/docs/publish/integration/) · [Benutzerdefinierte Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/)
