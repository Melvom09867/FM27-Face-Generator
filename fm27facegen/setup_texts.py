"""Texte für Installer, Deinstaller und Setup-Tab (alle Sprachen; es-419/pt-PT nutzen es/pt).

Bewusst eine eigene kleine Datei: der Installer lädt so nicht das ganze Generator-Paket.
Übersetzungen außer Deutsch sind KI-erstellt.
"""
from __future__ import annotations

_FALLBACK = {"es-419": "es", "pt-PT": "pt"}
_lang = "de"


def set_lang(code: str) -> None:
    global _lang
    _lang = code


def st(key: str, lang: str | None = None, **kw) -> str:
    code = lang or _lang
    code = _FALLBACK.get(code, code)
    table = TEXTS.get(code) or TEXTS["en"]
    text = table.get(key) or TEXTS["en"].get(key) or TEXTS["de"].get(key, key)
    return text.format(**kw) if kw else text


TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "title": "FM27 Face Generator – Installation",
        "lang.head": "Sprache wählen",
        "lang.hint": "Die Sprache gilt für die Installation und danach für den Generator.",
        "dl.title": "Download nicht möglich", "dl.head": "„{name}“ konnte nicht heruntergeladen werden.", "dl.text": "Vermutlich hat dein Virenscanner oder seine Web-Schutz-Funktion die Verbindung unterbrochen. So geht es trotzdem:", "dl.step1": "1. Die Datei im Browser herunterladen.", "dl.browser": "Im Browser herunterladen", "dl.step2": "2. Die Datei „{file}“ in diesen Ordner legen:", "dl.folder": "Ordner öffnen", "dl.step3": "3. Auf „Erneut versuchen“ klicken – die Datei wird erkannt und der Download übersprungen.", "dl.error": "Fehler: {error}",
        "lang.ai": "Alle Sprachen außer Deutsch wurden mit KI übersetzt.", "run.hide": "Details ausblenden", "gen.start_uninstall": "Deinstallation wird gestartet …", "gen.start_repair": "Einrichtung wird geprüft …",
        "btn.next": "Weiter", "btn.back": "Zurück", "btn.cancel": "Abbrechen", "btn.finish": "Fertig",
        "btn.browse": "Durchsuchen…", "btn.retry": "Erneut versuchen",
        "dir.head": "Installationsordner",
        "dir.hint": "Hier werden der Generator und – falls gewünscht – Forge mit den Modellen gespeichert.",
        "dir.free": "Freier Speicher: {free} – benötigt: ca. {need} GB",
        "dir.desktop": "Verknüpfung auf dem Desktop", "dir.startmenu": "Eintrag im Startmenü",
        "dir.err_pf": "Bitte keinen Ordner unter „Programme“ wählen – Forge braucht Schreibrechte im eigenen Ordner.",
        "dir.err_ascii": "Bitte einen Pfad ohne Umlaute und Sonderzeichen wählen – Forge kommt damit nicht zurecht.",
        "dir.err_empty": "Bitte einen Ordner wählen.",
        "dir.err_space": "Zu wenig freier Speicher: {free} frei, benötigt ca. {need} GB.",
        "gpu.nvidia": "Grafikkarte: {name}{vram} – passt für die lokale KI (Forge).",
        "gpu.other": "Grafikkarte: {name} – keine NVIDIA-Karte gefunden.",
        "gpu.unknown": "Die Grafikkarte konnte nicht erkannt werden.",
        "forge.head": "Bild-KI: Stable Diffusion WebUI Forge",
        "forge.text": "Forge erzeugt die Bilder lokal auf deiner Grafikkarte – schnell, kostenlos und in bester "
                      "Qualität. Danach wird das Bildmodell RealVisXL V5.0 Lightning geladen (ca. 7 GB).",
        "forge.other_text": "Ohne NVIDIA-Grafikkarte läuft Forge kaum oder gar nicht. Empfohlen ist der Online-Modus: "
                            "Die Bilder entstehen dann bei Pollinations.AI im Internet – ohne weitere Installation, "
                            "etwas weniger realistisch.",
        "forge.install": "Forge installieren", "forge.have": "Hab ich schon",
        "forge.online": "Online-Modus (empfohlen)", "forge.anyway": "Forge trotzdem installieren",
        "forge.pick": "Forge-Ordner auswählen (Ordner mit run.bat bzw. webui-user.bat)",
        "forge.bad": "In diesem Ordner wurde kein Forge gefunden (run.bat bzw. webui-user.bat fehlt).",
        "credits.head": "Credits – alles wird direkt beim Ersteller geladen:",
        "credits.by": "von", "credits.nc": "nur für nicht-kommerzielle Nutzung",
        "run.head": "FM27 FaceGenerator wird eingerichtet",
        "run.total": "Gesamt: {pct} % – noch ca. {eta}",
        "run.total_calc": "Gesamt: {pct} % – Restzeit wird berechnet …",
        "run.dl": "{done} von {total} · {speed}/s · noch {eta}",
        "run.elapsed": "läuft seit {t}",
        "run.log": "Details anzeigen",
        "run.cancel_q": "Einrichtung abbrechen? Bereits geladene Dateien bleiben erhalten – beim nächsten Start "
                        "geht es dort weiter.",
        "run.error": "Bei „{step}“ ist ein Fehler aufgetreten:\n{error}\n\nDu kannst es erneut versuchen – "
                     "fertige Schritte werden übersprungen.",
        "step.generator": "Generator installieren",
        "step.7zip": "Entpacker laden (7-Zip)",
        "step.forge_dl": "Forge herunterladen",
        "step.extract": "Forge entpacken",
        "step.update": "Forge aktualisieren",
        "step.api": "Forge für den Generator einstellen",
        "step.realvis": "RealVisXL V5.0 Lightning herunterladen",
        "step.faceid": "Gesichts-Erweiterung (FaceID) herunterladen",
        "step.first": "Forge zum ersten Mal starten (einmalig, dauert am längsten)",
        "step.test": "Testbild erzeugen",
        "step.face": "Gesichtserkennung einrichten (einmalig)",
        "step.finish": "Einstellungen, Verknüpfungen und Deinstaller",
        "done.head": "Fertig!",
        "done.ok": "Der FM27 Face Generator ist eingerichtet und kann sofort benutzt werden.",
        "done.faceid_fail": "Hinweis: Die Gesichts-Erweiterung (FaceID) konnte nicht eingerichtet werden. Der "
                            "Generator funktioniert trotzdem, nur das Altern ist ohne sie schwächer. Im Generator "
                            "unter „Setup“ → „Einrichtung prüfen / reparieren“ kannst du es erneut versuchen.",
        "done.online": "Der Generator ist auf den Online-Modus eingestellt.",
        "done.start": "Generator jetzt starten",
        "un.title": "FM27 Face Generator deinstallieren",
        "un.text": "Der Generator, seine Verknüpfungen und der Eintrag unter „Apps“ werden entfernt.",
        "un.forge": "Forge mit allen Modellen löschen",
        "un.forge_ext": "Forge wurde nicht vom Installer eingerichtet und bleibt erhalten.",
        "un.settings": "Einstellungen löschen (auch eigene Sprachen und gemerkter FM-Export)",
        "un.keep": "Deine erzeugten Bilder im FM-Ordner und FaceDrop bleiben immer erhalten.",
        "un.go": "Deinstallieren", "un.busy": "Wird entfernt …",
        "un.done": "Der FM27 Face Generator wurde entfernt.",
        "un.failed": "Einige Dateien ließen sich nicht löschen (läuft der Generator oder Forge noch?):\n{files}",
        "un.none": "Keine Installation gefunden.",
        "repair.title": "FM27 Face Generator – Einrichtung prüfen / reparieren",
        "tab.status": "Installation", "tab.credits": "Credits",
        "tab.repair": "Einrichtung prüfen / reparieren", "tab.uninstall": "Deinstallieren …",
        "tab.no_installer": "Nicht über den Installer eingerichtet – Reparieren und Deinstallieren gibt es nur "
                            "bei einer Installation mit FM27-Setup.exe.",
        "tab.installed": "Installiert in {dir} · Modus: {mode}",
        "mode.local": "lokal (Forge)", "mode.online": "online (Pollinations)",
        "gen.close": "Bitte schließe den FM27 Face Generator, damit er ersetzt bzw. entfernt werden kann.",
    },
    "en": {
        "title": "FM27 Face Generator – Setup",
        "lang.head": "Choose language",
        "lang.hint": "The language is used for the setup and afterwards for the generator.",
        "dl.title": "Download not possible", "dl.head": "\"{name}\" could not be downloaded.", "dl.text": "Your antivirus or its web protection probably interrupted the connection. Here's how it still works:", "dl.step1": "1. Download the file in your browser.", "dl.browser": "Download in browser", "dl.step2": "2. Put the file \"{file}\" into this folder:", "dl.folder": "Open folder", "dl.step3": "3. Click \"Try again\" – the file is detected and the download is skipped.", "dl.error": "Error: {error}",
        "lang.ai": "All languages except German were translated with AI.", "run.hide": "Hide details", "gen.start_uninstall": "Starting uninstall …", "gen.start_repair": "Checking setup …",
        "btn.next": "Next", "btn.back": "Back", "btn.cancel": "Cancel", "btn.finish": "Finish",
        "btn.browse": "Browse…", "btn.retry": "Try again",
        "dir.head": "Installation folder",
        "dir.hint": "The generator and – if wanted – Forge with its models are stored here.",
        "dir.free": "Free space: {free} – needed: approx. {need} GB",
        "dir.desktop": "Desktop shortcut", "dir.startmenu": "Start menu entry",
        "dir.err_pf": "Please don't choose a folder under \"Program Files\" – Forge needs write access to its own folder.",
        "dir.err_ascii": "Please choose a path without accents or special characters – Forge can't handle them.",
        "dir.err_empty": "Please choose a folder.",
        "dir.err_space": "Not enough free space: {free} free, approx. {need} GB needed.",
        "gpu.nvidia": "Graphics card: {name}{vram} – suitable for local AI (Forge).",
        "gpu.other": "Graphics card: {name} – no NVIDIA card found.",
        "gpu.unknown": "The graphics card could not be detected.",
        "forge.head": "Image AI: Stable Diffusion WebUI Forge",
        "forge.text": "Forge creates the images locally on your graphics card – fast, free and in the best quality. "
                      "Afterwards the image model RealVisXL V5.0 Lightning is downloaded (approx. 7 GB).",
        "forge.other_text": "Without an NVIDIA graphics card Forge hardly runs, if at all. The online mode is "
                            "recommended: images are then created by Pollinations.AI on the internet – no further "
                            "installation, a little less realistic.",
        "forge.install": "Install Forge", "forge.have": "I already have it",
        "forge.online": "Online mode (recommended)", "forge.anyway": "Install Forge anyway",
        "forge.pick": "Choose the Forge folder (folder with run.bat or webui-user.bat)",
        "forge.bad": "No Forge found in this folder (run.bat or webui-user.bat is missing).",
        "credits.head": "Credits – everything is downloaded directly from its creator:",
        "credits.by": "by", "credits.nc": "non-commercial use only",
        "run.head": "Setting up FM27 FaceGenerator",
        "run.total": "Total: {pct} % – approx. {eta} left",
        "run.total_calc": "Total: {pct} % – calculating remaining time …",
        "run.dl": "{done} of {total} · {speed}/s · {eta} left",
        "run.elapsed": "running for {t}",
        "run.log": "Show details",
        "run.cancel_q": "Cancel the setup? Files already downloaded are kept – the next run continues from there.",
        "run.error": "An error occurred at \"{step}\":\n{error}\n\nYou can try again – finished steps are skipped.",
        "step.generator": "Install generator",
        "step.7zip": "Download unpacker (7-Zip)",
        "step.forge_dl": "Download Forge",
        "step.extract": "Unpack Forge",
        "step.update": "Update Forge",
        "step.api": "Configure Forge for the generator",
        "step.realvis": "Download RealVisXL V5.0 Lightning",
        "step.faceid": "Download face extension (FaceID)",
        "step.first": "Start Forge for the first time (one-time, takes longest)",
        "step.test": "Create test image",
        "step.face": "Set up face recognition (one-time)",
        "step.finish": "Settings, shortcuts and uninstaller",
        "done.head": "Done!",
        "done.ok": "FM27 Face Generator is set up and ready to use.",
        "done.faceid_fail": "Note: the face extension (FaceID) could not be set up. The generator still works, only "
                            "ageing is weaker without it. You can try again in the generator under \"Setup\" → "
                            "\"Check / repair setup\".",
        "done.online": "The generator is set to online mode.",
        "done.start": "Start the generator now",
        "un.title": "Uninstall FM27 Face Generator",
        "un.text": "The generator, its shortcuts and the entry under \"Apps\" are removed.",
        "un.forge": "Delete Forge with all models",
        "un.forge_ext": "Forge was not set up by the installer and is kept.",
        "un.settings": "Delete settings (including own languages and the remembered FM export)",
        "un.keep": "Your created images in the FM folder and FaceDrop are always kept.",
        "un.go": "Uninstall", "un.busy": "Removing …",
        "un.done": "FM27 Face Generator has been removed.",
        "un.failed": "Some files could not be deleted (is the generator or Forge still running?):\n{files}",
        "un.none": "No installation found.",
        "repair.title": "FM27 Face Generator – check / repair setup",
        "tab.status": "Installation", "tab.credits": "Credits",
        "tab.repair": "Check / repair setup", "tab.uninstall": "Uninstall …",
        "tab.no_installer": "Not set up with the installer – repair and uninstall are only available for an "
                            "installation with FM27-Setup.exe.",
        "tab.installed": "Installed in {dir} · Mode: {mode}",
        "mode.local": "local (Forge)", "mode.online": "online (Pollinations)",
        "gen.close": "Please close FM27 Face Generator so it can be replaced or removed.",
    },
}

from .setup_texts_lang import MORE as _MORE  # noqa: E402

TEXTS.update(_MORE)
