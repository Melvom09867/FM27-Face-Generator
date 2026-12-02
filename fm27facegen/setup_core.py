"""Installer / Einrichtung / Deinstallation (ohne Oberfläche – die steckt in setup_wizard.py).

Grundsatz: Wir liefern nichts von anderen mit. Forge, RealVisXL, die Gesichts-Erweiterung und 7-Zip werden beim
Einrichten direkt von der Originalquelle geladen; die Credits stehen in CREDITS und werden angezeigt.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import requests

IS_WINDOWS = sys.platform.startswith("win")
CREATE_NO_WINDOW = 0x08000000

APP_NAME = "FM27 Face Generator"
DEFAULT_DIR = r"C:\FM27FaceGenerator"
GENERATOR_SUB = "FM27 Face Generator"   # Ordnername im ZIP und im Installationsordner
GENERATOR_EXE = "FM27-FaceGenerator.exe"
FORGE_SUB = "Forge"
SETUP_EXE = "FM27-Setup.exe"            # Kopie des Installers: Reparieren + Deinstallieren
MANIFEST = "installation.json"
PAYLOAD = "FM27-FaceGenerator-win.zip"
LITE_EXE = "FM27-Setup-lite.exe"         # kleines Wartungsprogramm (ohne Generator) -> wird als FM27-Setup.exe abgelegt
GENERATOR_ZIP_URL = ("https://github.com/Melvom09867/FM27-Face-Generator/releases/download/v{version}/"
                     "FM27-FaceGenerator-win.zip")
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FM27FaceGenerator"
NEED_GB = 25                            # Forge + Modelle + Gesichtserkennung + Puffer
NEED_GB_ONLINE = 1

FORGE_URL = ("https://github.com/lllyasviel/stable-diffusion-webui-forge/releases/download/latest/"
             "webui_forge_cu121_torch231.7z")
FORGE_ARCHIVE = FORGE_URL.rsplit("/", 1)[1]   # gleicher Name wie beim Download im Browser
SEVENZIP_URL = "https://www.7-zip.org/a/7zr.exe"
REALVIS_FILE = "RealVisXL_V5.0_Lightning_fp16.safetensors"
REALVIS_URL = f"https://huggingface.co/SG161222/RealVisXL_V5.0_Lightning/resolve/main/{REALVIS_FILE}"
UA = {"User-Agent": "FM27-FaceGenerator-Setup"}

# Wer hat was gemacht – wird im Installer bei jedem Download und im Setup-Tab des Generators angezeigt.
CREDITS = [
    {"key": "forge", "name": "Stable Diffusion WebUI Forge", "author": "lllyasviel", "license": "AGPL-3.0",
     "url": "https://github.com/lllyasviel/stable-diffusion-webui-forge"},
    {"key": "realvis", "name": "RealVisXL V5.0 Lightning", "author": "SG161222", "license": "openrail++",
     "url": "https://huggingface.co/SG161222/RealVisXL_V5.0_Lightning"},
    {"key": "faceid", "name": "IP-Adapter FaceID Plus v2", "author": "h94 (Tencent AI Lab)", "license": "",
     "url": "https://huggingface.co/h94/IP-Adapter-FaceID"},
    {"key": "insightface", "name": "InsightFace", "author": "deepinsight", "license": "non-commercial",
     "url": "https://github.com/deepinsight/insightface"},
    {"key": "7zip", "name": "7-Zip (7zr.exe)", "author": "Igor Pavlov", "license": "LGPL",
     "url": "https://www.7-zip.org"},
    {"key": "pollinations", "name": "Pollinations.AI", "author": "Pollinations", "license": "",
     "url": "https://pollinations.ai"},
]


def credit(key: str) -> dict:
    return next(c for c in CREDITS if c["key"] == key)


def credit_line(key: str) -> str:
    c = credit(key)
    lic = f" · {c['license']}" if c["license"] else ""
    return f"{c['name']} – {c['author']}{lic} · {c['url']}"


# ---------------------------------------------------------------------------------------------- Manifest
@dataclass
class Manifest:
    version: str = ""
    install_dir: str = ""
    language: str = "de"
    mode: str = "local"                 # local | online
    forge_dir: str = ""
    forge_ours: bool = False            # Forge wurde von uns installiert (nur dann darf der Deinstaller es löschen)
    faceid_ok: bool = False
    shortcuts: list[str] = field(default_factory=list)

    @staticmethod
    def load(install_dir: str | Path) -> "Manifest | None":
        p = Path(install_dir) / MANIFEST
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        m = Manifest()
        for k, v in data.items():
            if hasattr(m, k):
                setattr(m, k, v)
        return m

    def save(self) -> None:
        p = Path(self.install_dir) / MANIFEST
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def find_manifest(start: Path | None = None) -> Manifest | None:
    """Manifest neben dem Setup bzw. eine Ebene über dem Generator-Ordner."""
    start = start or Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    for cand in (start, start.parent):
        m = Manifest.load(cand)
        if m is not None:
            return m
    return None


# ---------------------------------------------------------------------------------------------- Prüfungen
def detect_gpu() -> tuple[str, str, int]:
    """('nvidia'|'other'|'unknown', Name, VRAM in MB)."""
    smi = shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if IS_WINDOWS else None)
    if smi and Path(smi).exists():
        try:
            out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=15,
                                 creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0).stdout
            line = out.strip().splitlines()[0]
            name, mem = [x.strip() for x in line.split(",")[:2]]
            return "nvidia", name, int(float(mem))
        except Exception:  # noqa: BLE001
            pass
    if IS_WINDOWS:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_VideoController).Name"],
                                 capture_output=True, text=True, timeout=20, creationflags=CREATE_NO_WINDOW).stdout
            names = [n.strip() for n in out.splitlines() if n.strip()]
            nv = next((n for n in names if "nvidia" in n.lower()), None)
            if nv:
                return "nvidia", nv, 0
            if names:
                return "other", ", ".join(names), 0
        except Exception:  # noqa: BLE001
            pass
    return "unknown", "", 0


def free_gb(path: str | Path) -> float:
    p = Path(path)
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free / 1024 ** 3
    except OSError:
        return 0.0


def path_problem(path: str | Path) -> str | None:
    """'programfiles' | 'nonascii' | 'empty' | None."""
    s = str(path).strip()
    if not s:
        return "empty"
    parts = [x.lower() for x in re.split(r"[\\/]+", s)]
    if any(x in ("program files", "program files (x86)", "programme", "programdata") for x in parts):
        return "programfiles"
    if not s.isascii():
        return "nonascii"
    return None


# ---------------------------------------------------------------------------------------------- Downloads
class Cancelled(Exception):
    pass


def download(url: str, target: Path, progress: Callable[[int, int], None] | None = None,
             cancel: threading.Event | None = None, session=None, retries: int = 5) -> Path:
    """Lädt mit Fortsetzen (Range) nach '<Ziel>.part' und benennt am Ende um. Vorhandene Ziele bleiben."""
    if target.is_file():
        size = target.stat().st_size
        if progress:
            progress(size, size)
        return target
    http = session or requests
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    attempt = 0
    while True:
        have = part.stat().st_size if part.exists() else 0
        headers = dict(UA)
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            with http.get(url, stream=True, timeout=60, headers=headers, allow_redirects=True) as r:
                if r.status_code == 416:      # schon komplett
                    break
                r.raise_for_status()
                if have and r.status_code != 206:
                    have = 0                  # Server kann nicht fortsetzen -> von vorn
                length = int(r.headers.get("Content-Length") or 0)
                total = have + length if length else 0
                with part.open("ab" if have else "wb") as f:
                    done = have
                    for chunk in r.iter_content(1 << 20):
                        if cancel is not None and cancel.is_set():
                            raise Cancelled
                        if chunk:
                            f.write(chunk)
                            done += len(chunk)
                            if progress:
                                progress(done, total)
            break
        except Cancelled:
            raise
        except (requests.RequestException, OSError):
            attempt += 1
            if attempt > retries:
                raise
            time.sleep(min(30, 3 * attempt))
    part.replace(target)
    return target


class Speed:
    """Gleitende Download-Geschwindigkeit (Bytes/s) für die Restzeit."""

    def __init__(self, window: float = 8.0):
        self.window = window
        self.samples: list[tuple[float, int]] = []

    def add(self, total_done: int, now: float | None = None) -> float:
        now = time.monotonic() if now is None else now
        self.samples.append((now, total_done))
        while len(self.samples) > 2 and now - self.samples[0][0] > self.window:
            self.samples.pop(0)
        return self.rate()

    def rate(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        (t0, b0), (t1, b1) = self.samples[0], self.samples[-1]
        return (b1 - b0) / (t1 - t0) if t1 > t0 else 0.0


def fmt_bytes(n: float) -> str:
    gb = n / 1024 ** 3
    return f"{gb:.2f} GB" if gb >= 1 else f"{n / 1024 ** 2:.0f} MB"


def fmt_duration(seconds: float) -> str:
    """'1 h 05 min', '4 min 10 s', '35 s'."""
    s = max(0, int(round(seconds)))
    if s >= 3600:
        return f"{s // 3600} h {s % 3600 // 60:02d} min"
    if s >= 60:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s} s"


# ---------------------------------------------------------------------------------------------- Forge
def extract_7z(sevenzip: Path, archive: Path, dest: Path, progress: Callable[[int], None] | None = None,
               cancel: threading.Event | None = None) -> None:
    """Entpackt mit 7zr.exe; Fortschritt in Prozent aus der Ausgabe (-bsp1)."""
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([str(sevenzip), "x", "-y", "-bsp1", "-bso0", f"-o{dest}", str(archive)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)
    buf = b""
    assert proc.stdout is not None
    while True:
        ch = proc.stdout.read(64)
        if not ch:
            break
        buf = (buf + ch)[-200:]
        hits = re.findall(rb"(\d{1,3})%", buf)
        if hits and progress:
            progress(min(100, int(hits[-1])))
        if cancel is not None and cancel.is_set():
            proc.kill()
            raise Cancelled
    if proc.wait() != 0:
        raise RuntimeError(f"7-Zip: Fehler {proc.returncode}")
    if progress:
        progress(100)


def windows_tar() -> str | None:
    """In Windows 10 (1803+) und 11 eingebauter Entpacker (bsdtar/libarchive, kann auch .7z)."""
    if not IS_WINDOWS:
        return None
    cand = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    return str(cand) if cand.is_file() else shutil.which("tar")


def extract_tar(archive: Path, dest: Path, progress: Callable[[float], None] | None = None,
                cancel: threading.Event | None = None, tar: str | None = None) -> None:
    """Ersatz für 7-Zip. Fortschritt grob über die Anzahl entpackter Dateien (-v listet jede Datei)."""
    tar = tar or windows_tar()
    if tar is None:
        raise RuntimeError("tar fehlt")
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([tar, "-xvf", str(archive), "-C", str(dest)], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, errors="replace",
                            creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)
    assert proc.stdout is not None
    n, tail = 0, []
    for line in proc.stdout:
        n += 1
        tail = (tail + [line.strip()])[-5:]
        if progress and n % 200 == 0:
            progress(min(0.95, n / 60000))   # Forge-Paket: einige zehntausend Dateien
        if cancel is not None and cancel.is_set():
            proc.kill()
            raise Cancelled
    if proc.wait() != 0:
        raise RuntimeError("tar: " + " | ".join(tail))
    if progress:
        progress(1.0)


def open_folder(path: Path) -> None:
    if IS_WINDOWS:
        os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])


def find_forge_root(folder: str | Path) -> Path | None:
    """Ordner mit run.bat + webui (One-Click-Paket) – auch eine Ebene tiefer (Archiv mit Unterordner)."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    cands = [folder] + [p for p in folder.iterdir() if p.is_dir()]
    for c in cands:
        if (c / "run.bat").is_file() and (c / "webui").is_dir():
            return c
    for c in cands:  # selbst installiertes Forge (git): webui-user.bat direkt im Ordner
        if (c / "webui-user.bat").is_file() and (c / "modules").is_dir():
            return c
    return None


def webui_user_bat(forge_dir: str | Path) -> Path | None:
    base = Path(forge_dir)
    for cand in (base / "webui" / "webui-user.bat", base / "webui-user.bat"):
        if cand.is_file():
            return cand
    return None


def models_root(forge_dir: str | Path) -> Path:
    base = Path(forge_dir)
    return base / "webui" / "models" if (base / "webui").is_dir() else base / "models"


def enable_api(forge_dir: str | Path) -> bool:
    """Trägt '--api' in COMMANDLINE_ARGS ein (vorhandene Schalter bleiben). True = geändert."""
    bat = webui_user_bat(forge_dir)
    if bat is None:
        raise FileNotFoundError("webui-user.bat")
    text = bat.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    pat = re.compile(r"^(\s*set\s+COMMANDLINE_ARGS\s*=)(.*)$", re.IGNORECASE)
    for i, ln in enumerate(lines):
        m = pat.match(ln)
        if m:
            if "--api" in m.group(2).split():
                return False
            args = m.group(2).strip()
            lines[i] = m.group(1) + (args + " --api" if args else "--api")
            break
    else:
        idx = next((i for i, ln in enumerate(lines) if re.match(r"\s*call\s+webui", ln, re.IGNORECASE)), len(lines))
        lines.insert(idx, "set COMMANDLINE_ARGS=--api")
    bat.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return True


def realvis_present(forge_dir: str | Path) -> Path | None:
    sd = models_root(forge_dir) / "Stable-diffusion"
    if not sd.is_dir():
        return None
    return next((p for p in sd.rglob("*.safetensors") if "realvisxl_v5.0_lightning" in p.name.lower()), None)


def run_hidden(cmd: list[str], cwd: Path, log: Callable[[str], None] | None = None, timeout: float = 1800,
               cancel: threading.Event | None = None) -> int:
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, errors="replace",
                            encoding="oem" if IS_WINDOWS else "utf-8",  # cmd-Ausgabe: OEM-Codepage (ü statt �)
                            creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)
    t0 = time.monotonic()
    assert proc.stdout is not None
    for line in proc.stdout:
        if log:
            log(line.rstrip())
        if (cancel is not None and cancel.is_set()) or time.monotonic() - t0 > timeout:
            proc.kill()
            if cancel is not None and cancel.is_set():
                raise Cancelled
            break
    return proc.wait()


def update_forge(forge_dir: Path, log: Callable[[str], None] | None = None,
                 cancel: threading.Event | None = None) -> int:
    """update.bat des Pakets (git pull) – vom Forge-Ersteller ausdrücklich empfohlen."""
    bat = forge_dir / "update.bat"
    if not bat.is_file():
        return 0
    return run_hidden(["cmd", "/c", str(bat)] if IS_WINDOWS else ["bash", str(bat)], forge_dir, log,
                      timeout=1200, cancel=cancel)


# Meilensteine im Forge-Log beim ersten Start -> grober Fortschritt (0–100)
FIRST_START_MARKS = [
    (r"Installing torch|Installing requirements|pip install", 15, "install"),
    (r"Cloning|Fetching updates", 25, "install"),
    (r"Launching Web UI", 55, "launch"),
    (r"Loading weights|Model loaded|StableDiffusionXL", 75, "model"),
    (r"Running on local URL", 90, "ready"),
]


def first_start_progress(log_text: str) -> tuple[int, str]:
    pct, phase = 5, "prepare"
    for pattern, p, ph in FIRST_START_MARKS:
        if re.search(pattern, log_text):
            pct, phase = max(pct, p), ph
    return pct, phase


def api_json(sd_url: str, path: str, method: str = "get", payload: dict | None = None, timeout: float = 600):
    url = sd_url.rstrip("/") + path
    r = requests.post(url, json=payload, timeout=timeout) if method == "post" else requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def select_realvis(sd_url: str) -> str | None:
    """RealVis als aktives Modell setzen. Ergebnis: Titel oder None."""
    try:
        api_json(sd_url, "/sdapi/v1/refresh-checkpoints", "post", {})
    except Exception:  # noqa: BLE001
        pass
    models = api_json(sd_url, "/sdapi/v1/sd-models")
    hit = next((m for m in models if "realvisxl_v5.0_lightning" in str(m.get("title", "")).lower()), None)
    if not hit:
        return None
    api_json(sd_url, "/sdapi/v1/options", "post", {"sd_model_checkpoint": hit["title"]})
    return hit["title"]


def test_image(sd_url: str) -> bool:
    """Ein kleines Testbild (lädt dabei das Modell in die Grafikkarte)."""
    payload = {"prompt": "headshot photo of a young football player, studio", "negative_prompt": "",
               "steps": 6, "cfg_scale": 1.5, "width": 512, "height": 512, "sampler_name": "DPM++ SDE",
               "scheduler": "Karras", "seed": 1}
    data = api_json(sd_url, "/sdapi/v1/txt2img", "post", payload, timeout=900)
    return bool(data.get("images"))


def test_faceid(sd_url: str, image_b64: str) -> str:
    """FaceID einmal benutzen: lädt Gesichtserkennung (InsightFace) + CLIP-H. '' = ok, sonst Fehlertext."""
    from . import faceid
    try:
        models = api_json(sd_url, "/controlnet/model_list?update=true").get("model_list", [])
    except Exception as exc:  # noqa: BLE001
        return f"ControlNet: {exc}"
    model = next((m for m in models if "faceid" in m.lower() and "plusv2" in m.lower()), None)
    if not model:
        return "FaceID-Modell nicht gefunden"
    payload = {"prompt": "headshot photo of a football player", "steps": 4, "cfg_scale": 1.5, "width": 512,
               "height": 512, "seed": 2,
               "alwayson_scripts": {"ControlNet": {"args": [faceid.controlnet_unit(model, image_b64, 0.8)]}}}
    try:
        api_json(sd_url, "/sdapi/v1/txt2img", "post", payload, timeout=1800)
    except Exception as exc:  # noqa: BLE001
        return str(exc)[:300]
    return ""


# ---------------------------------------------------------------------------------------------- Generator
def payload_zip() -> Path | None:
    """Im Installer eingebettetes Generator-ZIP (bzw. beim Entwickeln: dist/ oder aktueller Ordner)."""
    cands = []
    if getattr(sys, "_MEIPASS", None):
        cands.append(Path(sys._MEIPASS) / "payload" / PAYLOAD)  # noqa: SLF001
    cands += [Path.cwd() / PAYLOAD, Path.cwd() / "dist" / PAYLOAD]
    return next((c for c in cands if c.is_file()), None)


def install_generator(zip_path: Path, install_dir: Path, progress: Callable[[int], None] | None = None) -> Path:
    """Entpackt den Generator nach <Installationsordner>\\FM27 Face Generator (alte Programmdateien werden ersetzt,
    eigene Daten liegen ohnehin unter %APPDATA% bzw. im FM-Ordner)."""
    target = install_dir / GENERATOR_SUB
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        for i, name in enumerate(names, 1):
            norm = name.replace("\\", "/")  # ältere ZIP-Werkzeuge schreiben Backslashes
            rel = norm.split("/", 1)[1] if norm.startswith(GENERATOR_SUB + "/") else norm
            if not rel or rel.endswith("/"):
                continue
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, dest.open("wb") as out:
                shutil.copyfileobj(src, out)
            if progress and (i % 25 == 0 or i == len(names)):
                progress(int(i * 100 / len(names)))
    return target / GENERATOR_EXE


def write_generator_settings(language: str, mode: str, forge_dir: str = "", faceid_ok: bool = False,
                             path: Path | None = None) -> Path:
    """Einstellungen des Generators vorbelegen (ohne das Generator-Paket zu laden – hält den Installer klein)."""
    base = os.environ.get("APPDATA")
    cfg_dir = Path(base) / "FM27FaceGenerator" if base else Path.home() / ".fm27facegenerator"
    path = path or cfg_dir / "einstellungen.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"version": 6}
    data["language"] = language
    data["ask_language"] = False
    backend = data.setdefault("backend", {})
    if mode == "local":
        backend["backend"] = "Lokal: Stable Diffusion WebUI (A1111/Forge)"
        backend.setdefault("sd_url", "http://127.0.0.1:7860")
        backend["faceid"] = bool(faceid_ok)
        data["forge_dir"] = str(forge_dir)
        data["forge_autostart"] = True
    else:
        backend["backend"] = "Pollinations (online, kostenlos)"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------------------- Windows
def _ps(script: str, env: dict[str, str]) -> bool:
    if not IS_WINDOWS:
        return False
    e = dict(os.environ)
    e.update(env)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                           env=e, capture_output=True, timeout=60, creationflags=CREATE_NO_WINDOW)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def special_folder(name: str) -> Path | None:
    """'Desktop' oder 'Programs' (Startmenü) des angemeldeten Nutzers."""
    if not IS_WINDOWS:
        return None
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"[Environment]::GetFolderPath('{name}')"], capture_output=True, text=True,
                             timeout=30, creationflags=CREATE_NO_WINDOW).stdout.strip()
        return Path(out) if out else None
    except Exception:  # noqa: BLE001
        return None


def make_shortcut(lnk: Path, target: Path, args: str = "") -> bool:
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:FM_LNK);"
              "$s.TargetPath=$env:FM_TARGET;$s.Arguments=$env:FM_ARGS;"
              "$s.WorkingDirectory=$env:FM_WD;$s.IconLocation=$env:FM_TARGET+',0';$s.Save()")
    lnk.parent.mkdir(parents=True, exist_ok=True)
    return _ps(script, {"FM_LNK": str(lnk), "FM_TARGET": str(target), "FM_ARGS": args,
                        "FM_WD": str(target.parent)})


def register_uninstall(m: Manifest, setup_exe: Path, gen_exe: Path, version: str) -> None:
    if not IS_WINDOWS:
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        vals = {"DisplayName": APP_NAME, "DisplayVersion": version, "Publisher": "Melvom",
                "InstallLocation": m.install_dir, "DisplayIcon": str(gen_exe),
                "UninstallString": f'"{setup_exe}" --uninstall', "ModifyPath": f'"{setup_exe}" --repair',
                "URLInfoAbout": "https://github.com/Melvom09867/FM27-Face-Generator"}
        for name, val in vals.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 0)


def unregister_uninstall() -> None:
    if not IS_WINDOWS:
        return
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass


def copy_setup(install_dir: Path) -> Path | None:
    """Wartungsprogramm (Reparieren/Deinstallieren) als FM27-Setup.exe in den Installationsordner legen.
    Bevorzugt das kleine Programm ohne Generator (startet viel schneller als der 88-MB-Installer)."""
    if not getattr(sys, "frozen", False):
        return None
    lite = Path(getattr(sys, "_MEIPASS", "")) / "payload" / LITE_EXE
    src = lite if lite.is_file() else Path(sys.executable).resolve()
    dst = install_dir / SETUP_EXE
    if dst.exists() and dst.resolve() == src:
        return dst
    shutil.copy2(src, dst)
    return dst


# ---------------------------------------------------------------------------------------------- Deinstallieren
def remove_tree(path: Path, progress: Callable[[int], None] | None = None) -> list[str]:
    """Löscht einen Ordner mit Fortschritt. Ergebnis: Pfade, die sich nicht löschen ließen."""
    if not path.exists():
        return []
    files = [p for p in path.rglob("*") if p.is_file() or p.is_symlink()]
    failed: list[str] = []
    for i, f in enumerate(files, 1):
        try:
            os.chmod(f, 0o666)
            f.unlink()
        except OSError:
            failed.append(str(f))
        if progress and (i % 200 == 0 or i == len(files)):
            progress(int(i * 100 / max(1, len(files))))
    for d in sorted((p for p in path.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass
    try:
        path.rmdir()
    except OSError:
        if path.exists() and not failed:
            failed.append(str(path))
    return failed


def uninstall(m: Manifest, remove_forge: bool, remove_settings: bool,
              progress: Callable[[str, int], None] | None = None) -> list[str]:
    """Entfernt Generator, Verknüpfungen, Uninstall-Eintrag; optional Forge (nur eigenes) und Einstellungen.
    Erzeugte Bilder (FM-Ordner) und FaceDrop werden nie angefasst."""
    root = Path(m.install_dir)
    failed: list[str] = []
    for lnk in m.shortcuts:
        try:
            Path(lnk).unlink()
        except OSError:
            pass
    unregister_uninstall()
    failed += remove_tree(root / GENERATOR_SUB, (lambda p: progress("generator", p)) if progress else None)
    if remove_forge and m.forge_ours and m.forge_dir:
        failed += remove_tree(Path(m.forge_dir), (lambda p: progress("forge", p)) if progress else None)
    if remove_settings:
        base = os.environ.get("APPDATA")
        cfg = Path(base) / "FM27FaceGenerator" if base else Path.home() / ".fm27facegenerator"
        failed += remove_tree(cfg)
    for name in (MANIFEST, SETUP_EXE, "downloads"):
        p = root / name
        if p.is_dir():
            failed += remove_tree(p)
        else:
            try:
                p.unlink()
            except OSError:
                pass
    try:
        root.rmdir()   # nur wenn leer (z. B. Forge behalten -> Ordner bleibt)
    except OSError:
        pass
    return failed


def launch_detached(exe: Path, args: list[str] | None = None) -> None:
    """Programm völlig losgelöst starten (eigene Prozessgruppe, aus dem Job des Installers gelöst). Sonst bleibt der
    Installer im Task-Manager hängen („Angehalten“) und seine .exe lässt sich nicht löschen, solange das gestartete
    Programm läuft."""
    cmd = [str(exe), *(args or [])]
    if not IS_WINDOWS:
        subprocess.Popen(cmd, cwd=str(exe.parent), close_fds=True, start_new_session=True)
        return
    base = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    for flags in (base | 0x01000000, base):  # + CREATE_BREAKAWAY_FROM_JOB (geht nicht in jedem Job)
        try:
            subprocess.Popen(cmd, cwd=str(exe.parent), close_fds=True, creationflags=flags,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            continue
    raise OSError(f"Start fehlgeschlagen: {exe}")


def delete_self_later(install_dir: Path) -> None:
    """Nach dem Deinstallieren: die laufende FM27-Setup.exe (und den dann leeren Ordner) kurz nach dem Beenden
    löschen – eine .exe kann sich nicht selbst löschen, solange sie läuft."""
    if not (IS_WINDOWS and getattr(sys, "frozen", False)):
        return
    exe = Path(sys.executable).resolve()
    if exe.parent != Path(install_dir).resolve():
        return
    cmd = f'ping 127.0.0.1 -n 4 >nul & del /f /q "{exe}" & rmdir "{install_dir}"'
    for flags in (CREATE_NO_WINDOW | 0x00000200 | 0x01000000, CREATE_NO_WINDOW | 0x00000200):
        try:
            subprocess.Popen(["cmd", "/c", cmd], creationflags=flags, close_fds=True,
                             cwd=os.environ.get("TEMP", "C:\\"))
            return
        except OSError:
            continue


def relaunch_from_temp(args: list[str]) -> bool:
    """Deinstallieren: die .exe im Installationsordner kann sich nicht selbst löschen -> Kopie im Temp starten."""
    if not getattr(sys, "frozen", False) or "--from-temp" in args:
        return False
    import tempfile
    tmp = Path(tempfile.gettempdir()) / f"FM27-Uninstall-{os.getpid()}.exe"
    shutil.copy2(sys.executable, tmp)
    subprocess.Popen([str(tmp), *args, "--from-temp", f"--install-dir={Path(sys.executable).resolve().parent}"],
                     close_fds=True)
    return True
