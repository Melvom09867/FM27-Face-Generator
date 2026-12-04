"""1.8.8: Installer/Einrichtung/Deinstallation (ohne echte Downloads)."""
import json
import time
import zipfile
from pathlib import Path

import pytest

from fm27facegen import setup_core as core
from fm27facegen import setup_wizard as wiz
from fm27facegen.i18n import LANGUAGES
from fm27facegen.setup_texts import TEXTS, st


def test_texts_complete_for_all_languages():
    keys = set(TEXTS["de"])
    for code in LANGUAGES:
        for k in keys:
            assert st(k, lang=code), (code, k)
    assert st("btn.next", lang="es-419") == TEXTS["es"]["btn.next"]
    assert st("btn.next", lang="pt-PT") == TEXTS["pt"]["btn.next"]


def test_path_problems():
    assert core.path_problem(r"C:\Program Files\FM27") == "programfiles"
    assert core.path_problem(r"C:\Programme\FM27") == "programfiles"
    assert core.path_problem(r"C:\Spiele\Gesichter Müller") == "nonascii"
    assert core.path_problem("") == "empty"
    assert core.path_problem(r"C:\FM27FaceGenerator") is None
    assert core.path_problem(r"D:\Games\FM27 FaceGenerator") is None


def test_enable_api_keeps_existing_args(tmp_path):
    (tmp_path / "webui").mkdir()
    bat = tmp_path / "webui" / "webui-user.bat"
    bat.write_text("@echo off\nset COMMANDLINE_ARGS=--xformers\ncall webui.bat\n")
    assert core.enable_api(tmp_path) is True
    assert "set COMMANDLINE_ARGS=--xformers --api" in bat.read_text()
    assert core.enable_api(tmp_path) is False
    bat.write_text("@echo off\ncall webui.bat\n")
    core.enable_api(tmp_path)
    lines = bat.read_text().splitlines()
    assert lines.index("set COMMANDLINE_ARGS=--api") < lines.index("call webui.bat")


def test_find_forge_root_one_level_down(tmp_path):
    inner = tmp_path / "webui_forge_cu121_torch231"
    (inner / "webui").mkdir(parents=True)
    (inner / "run.bat").write_text("")
    assert core.find_forge_root(tmp_path) == inner
    assert core.find_forge_root(tmp_path / "nix") is None


def test_fmt_duration_and_bytes():
    assert core.fmt_duration(35) == "35 s"
    assert core.fmt_duration(250) == "4 min 10 s"
    assert core.fmt_duration(3900) == "1 h 05 min"
    assert core.fmt_bytes(6.94 * 1024 ** 3) == "6.94 GB"


def test_speed_estimate():
    sp = core.Speed(window=10)
    for i in range(6):
        sp.add(i * 10_000_000, now=100 + i)
    assert 9e6 < sp.rate() < 11e6


class FakeResp:
    def __init__(self, data: bytes, status=200, start=0):
        self.data, self.status_code = data[start:], status
        self.headers = {"Content-Length": str(len(self.data))}

    def raise_for_status(self):
        pass

    def iter_content(self, n):
        for i in range(0, len(self.data), 4):
            yield self.data[i:i + 4]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeHTTP:
    def __init__(self, data: bytes, fail_after: int | None = None):
        self.data, self.fail_after, self.calls = data, fail_after, []

    def get(self, url, stream=True, timeout=0, headers=None, allow_redirects=True):
        self.calls.append(dict(headers or {}))
        start = int(headers.get("Range", "bytes=0-")[6:-1]) if headers and "Range" in headers else 0
        resp = FakeResp(self.data, 206 if start else 200, start)
        if self.fail_after is not None:
            n, self.fail_after = self.fail_after, None
            resp.data = resp.data[:n]
            orig = resp.iter_content

            def broken(k):
                yield from orig(k)
                raise core.requests.ConnectionError("weg")
            resp.iter_content = broken
        return resp


def test_download_resumes_after_connection_loss(tmp_path, monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    data = bytes(range(200)) * 5
    http = FakeHTTP(data, fail_after=300)
    seen = []
    out = core.download("http://x/y.bin", tmp_path / "y.bin", lambda d, t: seen.append((d, t)), session=http)
    assert out.read_bytes() == data
    assert http.calls[1]["Range"] == "bytes=300-"
    assert seen[-1] == (len(data), len(data))
    assert not (tmp_path / "y.bin.part").exists()


def _payload(tmp_path: Path) -> Path:
    zp = tmp_path / core.PAYLOAD
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(f"{core.GENERATOR_SUB}/{core.GENERATOR_EXE}", b"exe")
        z.writestr(f"{core.GENERATOR_SUB}/_internal/x.dll", b"dll")
    return zp


def test_online_install_writes_settings_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    plan = wiz.Plan(install_dir=tmp_path / "inst", language="nl", mode="online", forge="none")
    e = wiz.Engine(plan)
    assert [s.key for s in e.steps] == ["generator", "finish"]
    e._main()
    assert e.finished and e.error is None
    assert (tmp_path / "inst" / core.GENERATOR_SUB / core.GENERATOR_EXE).read_bytes() == b"exe"
    cfg = json.loads((tmp_path / "appdata" / "FM27FaceGenerator" / "einstellungen.json").read_text())
    assert cfg["language"] == "nl" and cfg["ask_language"] is False
    assert cfg["backend"]["backend"].startswith("Pollinations")
    m = core.Manifest.load(tmp_path / "inst")
    assert m.mode == "online" and not m.forge_ours


def _fake_forge(root: Path) -> Path:
    (root / "webui" / "models" / "Stable-diffusion").mkdir(parents=True)
    (root / "run.bat").write_text("")
    (root / "webui" / "webui-user.bat").write_text("set COMMANDLINE_ARGS=\ncall webui.bat\n")
    return root


def test_local_install_with_existing_forge(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    forge = _fake_forge(tmp_path / "MyForge")
    got = []

    def fake_download(url, target, progress=None, cancel=None, session=None, retries=5):
        got.append((url, target))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        if progress:
            progress(1, 1)
        return target
    monkeypatch.setattr(core, "download", fake_download)
    monkeypatch.setattr(wiz.Engine, "_s_first", lambda self, s: None)
    monkeypatch.setattr(core, "select_realvis", lambda url: "RealVisXL_V5.0_Lightning_fp16")
    monkeypatch.setattr(core, "api_json", lambda *a, **k: {"images": ["AAAA"]})
    monkeypatch.setattr(core, "test_faceid", lambda url, b64: "")
    plan = wiz.Plan(install_dir=tmp_path / "inst", language="de", mode="local", forge="have", forge_dir=forge)
    e = wiz.Engine(plan)
    assert "forge_dl" not in [s.key for s in e.steps]
    e._main()
    assert e.finished and e.error is None, e.error
    assert "--api" in (forge / "webui" / "webui-user.bat").read_text()
    targets = {t.name: t for _u, t in got}
    assert targets[core.REALVIS_FILE].parent == forge / "webui" / "models" / "Stable-diffusion"
    assert (forge / "webui" / "models" / "ControlNet" / "ip-adapter-faceid-plusv2_sdxl.bin").is_file()
    cfg = json.loads((tmp_path / "appdata" / "FM27FaceGenerator" / "einstellungen.json").read_text())
    assert cfg["backend"]["backend"].startswith("Lokal") and cfg["backend"]["faceid"] is True
    assert cfg["forge_dir"] == str(forge) and cfg["forge_autostart"] is True
    m = core.Manifest.load(tmp_path / "inst")
    assert m.forge_ours is False and m.faceid_ok
    # zweiter Lauf (Reparieren): alles vorhanden -> Downloads werden übersprungen
    got.clear()
    e2 = wiz.Engine(wiz.Plan(install_dir=tmp_path / "inst", mode="local", forge="have", forge_dir=forge, repair=True))
    assert "generator" not in [s.key for s in e2.steps]
    e2._main()
    assert e2.finished and got == []


def test_faceid_failure_does_not_abort(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    forge = _fake_forge(tmp_path / "F")
    monkeypatch.setattr(core, "download", lambda url, target, *a, **k: (target.parent.mkdir(parents=True, exist_ok=True),
                                                                        target.write_bytes(b"x"))[1])
    monkeypatch.setattr(wiz.Engine, "_s_first", lambda self, s: None)
    monkeypatch.setattr(core, "select_realvis", lambda url: None)
    monkeypatch.setattr(core, "api_json", lambda *a, **k: {"images": ["AAAA"]})
    monkeypatch.setattr(core, "test_faceid", lambda url, b64: "insightface fehlt")
    e = wiz.Engine(wiz.Plan(install_dir=tmp_path / "i", mode="local", forge="have", forge_dir=forge))
    e._main()
    assert e.finished and not e.faceid_ok
    assert json.loads((tmp_path / "appdata" / "FM27FaceGenerator" / "einstellungen.json").read_text())[
        "backend"]["faceid"] is False


def test_models_downloaded_before_forge_exists_are_moved(tmp_path):
    plan = wiz.Plan(install_dir=tmp_path, mode="local", forge="install")
    e = wiz.Engine(plan)
    f = e._model_target("Stable-diffusion", core.REALVIS_FILE)
    assert f.parent == tmp_path / "downloads" / "models" / "Stable-diffusion"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"m")
    e.forge_dir = _fake_forge(tmp_path / "Forge" / "webui_forge")
    e._place_models()
    assert (e.forge_dir / "webui" / "models" / "Stable-diffusion" / core.REALVIS_FILE).read_bytes() == b"m"


def test_uninstall_keeps_foreign_forge_and_images(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    inst = tmp_path / "inst"
    (inst / core.GENERATOR_SUB).mkdir(parents=True)
    (inst / core.GENERATOR_SUB / core.GENERATOR_EXE).write_bytes(b"e")
    own_forge = _fake_forge(inst / "Forge" / "pkg")
    (tmp_path / "appdata" / "FM27FaceGenerator").mkdir(parents=True)
    (tmp_path / "appdata" / "FM27FaceGenerator" / "einstellungen.json").write_text("{}")
    images = tmp_path / "FM" / "graphics" / "faces" / "FM27 Face Generator"
    images.mkdir(parents=True)
    (images / "123.png").write_bytes(b"p")
    m = core.Manifest(install_dir=str(inst), forge_dir=str(own_forge), forge_ours=False)
    m.save()
    assert core.uninstall(m, remove_forge=True, remove_settings=False) == []
    assert not (inst / core.GENERATOR_SUB).exists() and own_forge.is_dir()   # nicht unser Forge -> bleibt
    assert (images / "123.png").is_file()
    assert (tmp_path / "appdata" / "FM27FaceGenerator" / "einstellungen.json").is_file()
    m.forge_ours = True
    core.uninstall(m, remove_forge=True, remove_settings=True)
    assert not own_forge.exists() and not (tmp_path / "appdata" / "FM27FaceGenerator").exists()
    assert (images / "123.png").is_file()


def test_first_start_progress_marks():
    assert core.first_start_progress("")[0] == 5
    assert core.first_start_progress("Installing requirements\nLaunching Web UI with arguments")[0] == 55
    assert core.first_start_progress("... Running on local URL:  http://127.0.0.1:7860")[0] == 90


def test_remaining_time_uses_parallel_chains():
    e = wiz.Engine(wiz.Plan(install_dir=Path("/tmp/x"), mode="local", forge="install"))
    pre = sum(s.est for s in e.steps if s.chain == "P")
    a = sum(s.est for s in e.steps if s.chain == "A")
    b = sum(s.est for s in e.steps if s.chain == "B")
    rest = sum(s.est for s in e.steps if s.chain == "S")
    assert [s.key for s in e.steps if s.chain == "P"] == ["7zip", "forge_dl"]   # Forge zuerst allein
    assert e.remaining() == pytest.approx(pre + max(a, b) + rest)
    s = e.step("realvis")
    s.status, s.total_b, s.done_b, s.t0 = "run", 1000, 500, time.monotonic()
    s.speed.add(0, now=1.0)
    s.speed.add(500, now=6.0)                     # 100 B/s -> 5 s Rest
    assert s.remaining() == pytest.approx(5.0)


def test_only_one_download_at_a_time(tmp_path, monkeypatch):
    """Forge lädt allein; RealVis/FaceID starten erst danach (parallel zum Entpacken), nie zwei Downloads zugleich."""
    import threading
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    active, peak, order = [0], [0], []
    lock = threading.Lock()

    def fake_download(url, target, progress=None, cancel=None, session=None, retries=5):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            order.append(target.name)
        time.sleep(0.05)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        with lock:
            active[0] -= 1
        return target

    def fake_extract(sevenzip, archive, dest, progress=None, cancel=None):
        time.sleep(0.1)
        _fake_forge(dest / "webui_forge_cu121_torch231")
    monkeypatch.setattr(core, "download", fake_download)
    monkeypatch.setattr(core, "extract_7z", fake_extract)
    monkeypatch.setattr(core, "update_forge", lambda *a, **k: 0)
    monkeypatch.setattr(wiz.Engine, "_s_first", lambda self, s: self._place_models())
    monkeypatch.setattr(core, "select_realvis", lambda url: "x")
    monkeypatch.setattr(core, "api_json", lambda *a, **k: {"images": ["AAAA"]})
    monkeypatch.setattr(core, "test_faceid", lambda url, b64: "")
    e = wiz.Engine(wiz.Plan(install_dir=tmp_path / "inst", mode="local", forge="install"))
    e._main()
    assert e.finished, e.error
    assert peak[0] == 1
    assert order[:2] == ["7zr.exe", core.FORGE_ARCHIVE] and order[2] == core.REALVIS_FILE
    root = core.find_forge_root(tmp_path / "inst" / "Forge")
    assert (core.models_root(root) / "Stable-diffusion" / core.REALVIS_FILE).is_file()
    assert core.Manifest.load(tmp_path / "inst").forge_ours


def test_failed_download_offers_manual_way_and_detects_file(tmp_path, monkeypatch):
    """Download scheitert (Virenscanner): DownloadFailed mit Link + Zielordner; liegt die Datei danach dort,
    wird der Download übersprungen."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    monkeypatch.setattr(core, "windows_tar", lambda: None)       # kein Ersatz-Entpacker

    def blocked(url, target, *a, **k):
        if target.is_file():
            return target
        raise core.requests.ConnectionError(("Connection aborted.", PermissionError(13, "Permission denied")))
    monkeypatch.setattr(core, "download", blocked)
    e = wiz.Engine(wiz.Plan(install_dir=tmp_path / "inst", mode="local", forge="install"))
    e._main()
    d = e.download_failed
    assert d is not None and e.error[0] == "7zip"
    assert d.url == core.SEVENZIP_URL and d.target == tmp_path / "inst" / "downloads" / "7zr.exe"
    d.target.parent.mkdir(parents=True, exist_ok=True)
    d.target.write_bytes(b"7z")                                   # von Hand aus dem Browser hineingelegt
    e2 = wiz.Engine(wiz.Plan(install_dir=tmp_path / "inst", mode="local", forge="install"))
    e2._main()
    assert e2.download_failed is not None and e2.download_failed.target.name == core.FORGE_ARCHIVE


def test_windows_tar_replaces_7zip_when_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(core, "payload_zip", lambda: _payload(tmp_path))
    monkeypatch.setattr(core, "windows_tar", lambda: "tar.exe")
    used = []

    def dl(url, target, *a, **k):
        if target.name == "7zr.exe":
            raise core.requests.ConnectionError("blocked")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        return target
    monkeypatch.setattr(core, "download", dl)
    monkeypatch.setattr(core, "extract_tar", lambda archive, dest, *a, **k: (used.append(archive.name),
                                                                           _fake_forge(dest / "pkg")))
    monkeypatch.setattr(core, "update_forge", lambda *a, **k: 0)
    monkeypatch.setattr(wiz.Engine, "_s_first", lambda self, s: self._place_models())
    monkeypatch.setattr(core, "select_realvis", lambda url: "x")
    monkeypatch.setattr(core, "api_json", lambda *a, **k: {"images": ["AAAA"]})
    monkeypatch.setattr(core, "test_faceid", lambda url, b64: "")
    e = wiz.Engine(wiz.Plan(install_dir=tmp_path / "inst", mode="local", forge="install"))
    e._main()
    assert e.finished, e.error
    assert used == [core.FORGE_ARCHIVE] and e.step("7zip").status == "skip"


def test_v7_switches_old_default_crop_to_shoulders(tmp_path):
    from fm27facegen import settings as sm
    p = tmp_path / "e.json"
    p.write_text(json.dumps({"version": 6, "process": {"zoom": 1.6, "face_y": 0.56}}), encoding="utf-8")
    s = sm.load(p)
    assert (s.process.zoom, s.process.face_y) == (2.1, 0.5)
    p.write_text(json.dumps({"version": 6, "process": {"zoom": 1.8, "face_y": 0.56}}), encoding="utf-8")
    assert sm.load(p).process.zoom == 1.8                    # eigene Einstellung bleibt


def test_strands_and_chin_shadow_survive_cleanup():
    """Helle, strukturierte Strähnen in Hintergrundfarbe bleiben; glatte Hintergrundreste verschwinden."""
    import numpy as np
    from PIL import Image
    from fm27facegen import imaging
    rng = np.random.default_rng(1)
    h = w = 400
    rgb = np.full((h, w, 3), 128, np.uint8)                     # grauer Studiohintergrund
    face = (130, 120, 140, 160)
    rgb[100:300, 120:280] = (200, 150, 120)                      # Kopf/Haut
    strands = rng.integers(100, 160, (40, 160))                  # helle, strukturierte Strähnen ~ Hintergrundgrau
    rgb[60:100, 120:280] = np.stack([strands] * 3, axis=2)
    rgb[30:55, 300:340] = 129                                    # glatter Hintergrundfleck neben dem Kopf
    alpha = np.zeros((h, w), np.float32)
    alpha[60:300, 120:280] = 1.0
    alpha[30:55, 300:340] = 1.0                                  # Modell hält den Fleck für "Person"
    out = imaging._clean_alpha(Image.fromarray(rgb), alpha, face)
    assert out[70:95, 140:260].mean() > 0.9                      # Strähnen bleiben
    assert out[35:50, 305:335].mean() < 0.1                      # Hintergrundfleck weg
