# Releases für MiniPBX for Home Assistant

Die Integrationsversion `0.2.0` nutzt die Detail- und Anruf-API von MiniPBX `v0.1.2`. Die Anleitung zur Installation und Aktualisierung steht im [README](README.md).

## Eine neue Version vorbereiten

1. Aktualisiere die Versionsnummer in `custom_components/minipbx/manifest.json`. Aktualisiere die Mindestversion in `hacs.json`, wenn sich die Home-Assistant-Anforderung geändert hat.
2. Führe die Tests und Formatprüfungen aus dem README aus. Prüfe den Inhalt des Repositorys vor der Veröffentlichung. Verwende ausschließlich fiktive Anlagenadressen und Zugriffsschlüssel in Tests und Beispielen.
3. Committe den geprüften Stand und erstelle auf diesem Commit den zur Manifestversion passenden Tag. Hier ist ein Beispiel für eine spätere Version.

```sh
git status --short
git diff --check
git tag -a v0.2.1 -m "MiniPBX for Home Assistant 0.2.1"
git push origin main
git push origin v0.2.1
```

## Ein Release veröffentlichen

1. Öffne im GitHub-Repository **Releases → Draft a new release**.
2. Wähle den vorhandenen Tag und verwende die zugehörige Versionsnummer im Titel. Beschreibe die Änderungen und die erforderliche Home-Assistant-Version.
3. Wähle **Publish release**. HACS lädt die Integration aus dem Inhalt des Tags. GitHub erzeugt die Quellarchive automatisch.
4. Prüfe in HACS, ob die neue Version im benutzerdefinierten Repository angezeigt wird und sich herunterladen lässt. Prüfe nach dem Neustart von Home Assistant die bestehende Konfiguration und die Entitäten.

[GitHub-Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository) · [HACS-Integrationen](https://www.hacs.xyz/docs/publish/integration/) · [Benutzerdefinierte HACS-Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/)
