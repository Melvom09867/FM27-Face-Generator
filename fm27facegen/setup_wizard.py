"""FM27-Setup.exe: Installer, Reparieren und Deinstallieren (Oberfläche + Ablauf der Einrichtungsschritte).

Aufruf:  FM27-Setup.exe            -> Installation
         FM27-Setup.exe --repair   -> Einrichtung prüfen/reparieren (fertige Schritte werden übersprungen)
         FM27-Setup.exe --uninstall
"""
from __future__ import annotations

import base64
import collections
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from . import __version__, setup_core as core, theme
from .i18n import LANGUAGES
from .setup_texts import set_lang, st

SD_URL = "http://127.0.0.1:7860"
EXTRACT_MARK = ".fm27_extracted"
UPDATE_MARK = ".fm27_updated"


# ====================================================================================== Ablauf (ohne Oberfläche)
@dataclass
class Plan:
    install_dir: Path
    language: str = "de"
    mode: str = "local"            # local | online
    forge: str = "install"         # install | have
    forge_dir: Path | None = None  # bei 'have' (bzw. Reparieren)
    desktop: bool = True
    startmenu: bool = True
    repair: bool = False


@dataclass
class Step:
    key: str
    chain: str          # P = Forge laden (allein, volle Leitung), danach parallel: A = Forge entpacken/einrichten,
                        # B = Modell-Downloads (immer nur EIN Download gleichzeitig); S = nacheinander
    est: float          # geschätzte Sekunden (für die Gesamt-Restzeit)
    credit: str = ""
    status: str = "wait"  # wait | run | done | skip | fail
    frac: float = 0.0
    detail: str = ""
    done_b: int = 0
    total_b: int = 0
    t0: float = 0.0
    speed: core.Speed = field(default_factory=core.Speed)

    def remaining(self) -> float:
        if self.status in ("done", "skip", "fail"):
            return 0.0
        if self.total_b:
            rate = self.speed.rate()
            left = max(0, self.total_b - self.done_b)
            return left / rate if rate > 1 else self.est * (1 - self.frac)
        if self.status == "run":
            el = time.monotonic() - self.t0
            guess = self.est * (1 - self.frac)
            return max(guess, 30.0) if el > self.est else guess
        return self.est


class Engine:
    """Führt die Schritte in Threads aus; die Oberfläche liest den Zustand alle 250 ms (Tk bleibt im Hauptthread)."""

    def __init__(self, plan: Plan):
        self.plan = plan
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.log: collections.deque[str] = collections.deque(maxlen=400)
        self.error: tuple[str, str] | None = None
        self.download_failed: DownloadFailed | None = None
        self.finished = False
        self.faceid_ok = False
        self.forge_dir: Path | None = plan.forge_dir
        self.forge = None
        self.test_b64 = ""
        self.t_start = time.monotonic()
        self.downloads = plan.install_dir / "downloads"
        self.steps = self._build()
        self._a_done = threading.Event()
        self._b_done = threading.Event()

    # ---------------------------------------------------------------- Plan -> Schritte
    def _build(self) -> list[Step]:
        p = self.plan
        steps = []
        if not (p.repair and (p.install_dir / core.GENERATOR_SUB / core.GENERATOR_EXE).is_file()):
            steps.append(Step("generator", "S", 15))
        if p.mode == "local":
            if p.forge == "install":
                steps += [Step("7zip", "P", 5, "7zip"), Step("forge_dl", "P", 240, "forge"),
                          Step("extract", "A", 240, "forge"), Step("update", "A", 120, "forge")]
            steps += [Step("api", "A", 2, "forge"),
                      Step("realvis", "B", 700, "realvis"), Step("faceid", "B", 200, "faceid"),
                      Step("first", "S", 600, "forge"), Step("test", "S", 90, "realvis"),
                      Step("face", "S", 300, "insightface")]
        steps.append(Step("finish", "S", 10))
        return steps

    def step(self, key: str) -> Step | None:
        return next((s for s in self.steps if s.key == key), None)

    def say(self, text: str) -> None:
        with self.lock:
            self.log.append(text)

    # ---------------------------------------------------------------- Restzeit
    def remaining(self) -> float:
        pre = sum(s.remaining() for s in self.steps if s.chain == "P")
        a = sum(s.remaining() for s in self.steps if s.chain == "A")
        b = sum(s.remaining() for s in self.steps if s.chain == "B")
        rest = sum(s.remaining() for s in self.steps if s.chain == "S")
        return pre + max(a, b) + rest

    def known_rate(self) -> bool:
        """Restzeit erst zeigen, wenn bei laufenden Downloads eine Geschwindigkeit bekannt ist."""
        return all(s.speed.rate() > 1 for s in self.steps if s.status == "run" and s.total_b)

    def overall(self) -> float:
        el = time.monotonic() - self.t_start
        rem = self.remaining()
        return 1.0 if self.finished else min(0.99, el / max(1.0, el + rem))

    # ---------------------------------------------------------------- Start
    def start(self) -> None:
        threading.Thread(target=self._main, daemon=True).start()

    def _run(self, key: str, fn: Callable[[Step], None]) -> None:
        s = self.step(key)
        if s is None:
            return
        if self.cancel.is_set():
            raise core.Cancelled
        s.status, s.t0 = "run", time.monotonic()
        self.say(f"▶ {st('step.' + key)}")
        try:
            fn(s)
        except core.Cancelled:
            s.status = "wait"
            raise
        except Exception as exc:  # noqa: BLE001
            s.status = "fail"
            raise StepError(key, exc) from exc
        if s.status == "run":
            s.status, s.frac = "done", 1.0

    def _main(self) -> None:
        try:
            self._run("generator", self._s_generator)
            if self.plan.mode == "local":
                errors: list[BaseException] = []

                def chain(keys: list[tuple[str, Callable]], done: threading.Event) -> None:
                    try:
                        for k, fn in keys:
                            self._run(k, fn)
                    except BaseException as exc:  # noqa: BLE001
                        errors.append(exc)
                        self.cancel.set()  # andere Kette auch anhalten
                    finally:
                        done.set()

                # Forge zuerst allein laden (volle Geschwindigkeit). Während Forge entpackt/aktualisiert wird, lädt
                # RealVis, danach FaceID – so läuft immer nur ein Download und die Leitung steht nie still.
                self._run("7zip", self._s_7zip)
                self._run("forge_dl", self._s_forge_dl)
                a = [("extract", self._s_extract), ("update", self._s_update), ("api", self._s_api)]
                b = [("realvis", self._s_realvis), ("faceid", self._s_faceid)]
                ta = threading.Thread(target=chain, args=(a, self._a_done), daemon=True)
                tb = threading.Thread(target=chain, args=(b, self._b_done), daemon=True)
                ta.start(), tb.start()
                ta.join(), tb.join()
                real = [e for e in errors if not isinstance(e, core.Cancelled)]
                if real:
                    raise real[0]
                if errors:
                    raise errors[0]
                self._run("first", self._s_first)
                self._run("test", self._s_test)
                self._run("face", self._s_face)
            self._run("finish", self._s_finish)
            self.finished = True
        except core.Cancelled:
            self.error = ("cancel", "")
        except StepError as exc:
            self.error = (exc.key, str(exc.cause))
            self.download_failed = exc.cause if isinstance(exc.cause, DownloadFailed) else None
            self.say(f"✗ {exc.cause}")
        except Exception as exc:  # noqa: BLE001
            self.error = ("?", str(exc))
        finally:
            if self.forge is not None and not self.finished:
                self.forge.stop()

    # ---------------------------------------------------------------- Hilfen
    def _dl(self, s: Step, url: str, target: Path, expected: int = 0, name: str = "",
            prog: Callable[[int, int], None] | None = None) -> None:
        """Download mit Fortschritt. Scheitert er (auch nach mehreren Versuchen), gibt es DownloadFailed: die
        Oberfläche bietet dann den Weg über den Browser an (Datei in den Zielordner legen -> wird erkannt)."""
        if prog is None:
            s.total_b = expected

            def prog(done: int, total: int) -> None:
                s.done_b, s.total_b = done, total or expected or done
                s.speed.add(done)
                s.frac = done / s.total_b if s.total_b else 0
        try:
            core.download(url, target, prog, self.cancel, retries=8)
        except core.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            part = target.with_name(target.name + ".part")
            got = part.stat().st_size if part.exists() else 0
            self.say(f"✗ {target.name}: {core.fmt_bytes(got)} geladen – {exc}")
            raise DownloadFailed(name or target.name, url, target, exc) from exc

    def _forge_root_installed(self) -> Path | None:
        base = self.plan.install_dir / core.FORGE_SUB
        if (base / EXTRACT_MARK).is_file():
            return core.find_forge_root(base)
        return None

    # ---------------------------------------------------------------- Schritte
    def _s_generator(self, s: Step) -> None:
        zp = core.payload_zip()
        if zp is None:  # kleines Wartungsprogramm (Reparieren) hat den Generator nicht dabei -> von GitHub laden
            zp = self.downloads / core.PAYLOAD
            self._dl(s, core.GENERATOR_ZIP_URL.format(version=__version__), zp, 80_000_000)
            s.total_b = 0
        self.plan.install_dir.mkdir(parents=True, exist_ok=True)
        try:
            core.install_generator(zp, self.plan.install_dir, lambda p: setattr(s, "frac", p / 100))
        except PermissionError as exc:
            raise RuntimeError(st("gen.close")) from exc

    def _s_7zip(self, s: Step) -> None:
        if self._forge_root_installed():
            s.status = "skip"
            return
        try:
            self._dl(s, core.SEVENZIP_URL, self.downloads / "7zr.exe", 600_000, "7-Zip (7zr.exe)")
        except DownloadFailed as exc:
            # Ersatz: in Windows 10/11 eingebauter Entpacker (tar) – dann braucht es keine .exe aus dem Netz
            if core.windows_tar() is None:
                raise
            self.say(f"7-Zip nicht ladbar ({exc}) – nutze den Windows-Entpacker (tar).")
            s.status = "skip"

    def _s_forge_dl(self, s: Step) -> None:
        if self._forge_root_installed():
            s.status = "skip"
            return
        self._dl(s, core.FORGE_URL, self.downloads / core.FORGE_ARCHIVE, 1_800_000_000, "Forge")

    def _s_extract(self, s: Step) -> None:
        root = self._forge_root_installed()
        if root is None:
            base = self.plan.install_dir / core.FORGE_SUB
            archive = self.downloads / core.FORGE_ARCHIVE
            sevenzip = self.downloads / "7zr.exe"
            if sevenzip.is_file():
                core.extract_7z(sevenzip, archive, base, lambda p: setattr(s, "frac", p / 100), self.cancel)
            else:
                try:
                    core.extract_tar(archive, base, lambda f: setattr(s, "frac", f), self.cancel)
                except core.Cancelled:
                    raise
                except Exception as exc:  # noqa: BLE001 – Windows-Entpacker kann das Paket nicht -> 7-Zip von Hand
                    self.say(f"tar: {exc}")
                    raise DownloadFailed("7-Zip (7zr.exe)", core.SEVENZIP_URL, sevenzip, exc) from exc
            root = core.find_forge_root(base)
            if root is None:
                raise RuntimeError("run.bat nicht gefunden")
            (base / EXTRACT_MARK).write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
            try:
                archive.unlink()  # 1,7 GB wieder frei
            except OSError:
                pass
        else:
            s.status = "skip"
        self.forge_dir = root

    def _s_update(self, s: Step) -> None:
        assert self.forge_dir is not None
        mark = self.forge_dir / UPDATE_MARK
        if mark.is_file():
            s.status = "skip"
            return
        lines = [0]

        def log(line: str) -> None:
            lines[0] += 1
            s.frac = min(0.95, lines[0] / 60)
            if line.strip():
                self.say(line)
        rc = core.update_forge(self.forge_dir, log, self.cancel)
        self.say(f"update.bat: {rc}")
        mark.write_text(str(rc), encoding="utf-8")

    def _s_api(self, s: Step) -> None:
        if self.forge_dir is None:
            self.forge_dir = self.plan.forge_dir
        if self.forge_dir is None:
            raise RuntimeError("Forge-Ordner unbekannt")
        if core.enable_api(self.forge_dir):
            self.say("webui-user.bat: --api")

    def _model_target(self, sub: str, name: str) -> Path:
        """Mit vorhandenem Forge direkt in dessen Modellordner, sonst erst in 'downloads' (Forge entsteht parallel)."""
        if self.plan.forge == "have" and self.plan.forge_dir is not None:
            return core.models_root(self.plan.forge_dir) / sub / name
        root = self._forge_root_installed()
        if root is not None and (core.models_root(root) / sub / name).is_file():
            return core.models_root(root) / sub / name
        return self.downloads / "models" / sub / name

    def _s_realvis(self, s: Step) -> None:
        fd = self.plan.forge_dir if self.plan.forge == "have" else self._forge_root_installed()
        if fd is not None and core.realvis_present(fd):
            s.status = "skip"
            return
        self._dl(s, core.REALVIS_URL, self._model_target("Stable-diffusion", core.REALVIS_FILE), 6_938_040_682,
                 "RealVisXL V5.0 Lightning")

    def _s_faceid(self, s: Step) -> None:
        from . import faceid
        files = [(n, sub, size) for n, sub, size in faceid.FILES]
        total = sum(size for *_x, size in files)
        done_before = 0
        s.total_b = total
        for name, sub, size in files:
            target = self._model_target(sub, name)
            fd = self.plan.forge_dir if self.plan.forge == "have" else self._forge_root_installed()
            if fd is not None and (core.models_root(fd) / sub / name).is_file():
                done_before += size
                continue

            def prog(done: int, _t: int, base=done_before) -> None:
                s.done_b = base + done
                s.speed.add(s.done_b)
                s.frac = s.done_b / total
            self._dl(s, faceid.HF + name, target, size, f"FaceID ({name})", prog)
            done_before += size
        if done_before >= total and s.done_b == 0:
            s.status = "skip"

    def _place_models(self) -> None:
        """Modelle aus 'downloads' in Forges Ordner verschieben (gleiches Laufwerk -> sofort)."""
        src = self.downloads / "models"
        if not src.is_dir() or self.forge_dir is None:
            return
        dst_root = core.models_root(self.forge_dir)
        for f in src.rglob("*"):
            if f.is_file() and not f.name.endswith(".part"):
                dst = dst_root / f.relative_to(src)
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    shutil.move(str(f), str(dst))
        shutil.rmtree(src, ignore_errors=True)

    def _s_first(self, s: Step) -> None:
        from .forge import ForgeManager, api_state
        self._place_models()
        if api_state(SD_URL) == "ready":
            self.say("Forge läuft bereits.")
            return
        log_path = self.plan.install_dir / "forge_erster_start.log"
        self.forge = ForgeManager(log_path)
        self.forge.start(self.forge_dir)
        pos = [0]

        def tick(_sec: int) -> None:
            try:
                text = log_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return
            for line in text[pos[0]:].splitlines():
                if line.strip():
                    self.say(line[:300])
            pos[0] = len(text)
            pct, _phase = core.first_start_progress(text)
            s.frac = pct / 100
        res = self.forge.wait_ready(SD_URL, timeout=5400, on_tick=tick)
        if res != "ready":
            tail = "\n".join(list(self.log)[-6:])
            raise RuntimeError(f"Forge: {res}\n{tail}")

    def _s_test(self, s: Step) -> None:
        title = core.select_realvis(SD_URL)
        self.say(f"Modell: {title or '?'}")
        s.frac = 0.3
        data = core.api_json(SD_URL, "/sdapi/v1/txt2img", "post", {
            "prompt": "headshot photo of a young football player, neutral studio background",
            "steps": 6, "cfg_scale": 1.5, "width": 512, "height": 512, "sampler_name": "DPM++ SDE",
            "scheduler": "Karras", "seed": 1}, timeout=900)
        self.test_b64 = (data.get("images") or [""])[0]
        if not self.test_b64:
            raise RuntimeError("Kein Testbild")

    def _s_face(self, s: Step) -> None:
        err = core.test_faceid(SD_URL, self.test_b64)
        self.faceid_ok = not err
        if err:
            self.say(f"FaceID: {err}")
            s.status = "skip"   # kein Abbruch – der Generator funktioniert auch ohne

    def _s_finish(self, s: Step) -> None:
        p = self.plan
        if self.forge is not None:
            self.forge.stop()
            self.forge = None
        gen_exe = p.install_dir / core.GENERATOR_SUB / core.GENERATOR_EXE
        old = core.Manifest.load(p.install_dir)
        m = core.Manifest(version=__version__, install_dir=str(p.install_dir), language=p.language, mode=p.mode,
                          forge_dir=str(self.forge_dir or ""),
                          forge_ours=(p.forge == "install" and p.mode == "local") or bool(old and old.forge_ours),
                          faceid_ok=self.faceid_ok)
        core.write_generator_settings(p.language, p.mode, str(self.forge_dir or ""), self.faceid_ok)
        setup_exe = core.copy_setup(p.install_dir)
        shortcuts = []
        for wanted, folder in ((p.desktop, "Desktop"), (p.startmenu, "Programs")):
            if wanted:
                base = core.special_folder(folder)
                if base is not None:
                    lnk = base / f"{core.APP_NAME}.lnk"
                    if core.make_shortcut(lnk, gen_exe):
                        shortcuts.append(str(lnk))
        m.shortcuts = sorted(set(shortcuts + (old.shortcuts if old else [])))
        m.save()
        if setup_exe is not None:
            try:
                core.register_uninstall(m, setup_exe, gen_exe, __version__)
            except OSError as exc:
                self.say(f"Registry: {exc}")
        shutil.rmtree(self.downloads, ignore_errors=True)


class DownloadFailed(Exception):
    """Download ging nicht (meist Virenscanner/Web-Schutz). Enthält alles für den Weg über den Browser."""

    def __init__(self, name: str, url: str, target: Path, cause: BaseException):
        super().__init__(str(cause))
        self.name, self.url, self.target, self.cause = name, url, target, cause


class StepError(Exception):
    def __init__(self, key: str, cause: BaseException):
        super().__init__(str(cause))
        self.key, self.cause = key, cause


# ====================================================================================== Oberfläche
def system_language() -> str:
    code = ""
    try:
        if core.IS_WINDOWS:
            import ctypes
            import locale
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        else:
            code = os.environ.get("LANG", "")
    except Exception:  # noqa: BLE001
        code = ""
    code = code.replace("-", "_")
    low = code.lower()
    if low.startswith("pt_pt"):
        return "pt-PT"
    if low.startswith("es_") and not low.startswith("es_es"):
        return "es-419"
    if low[:2] in ("nb", "nn"):
        return "no"
    return low[:2] if low[:2] in LANGUAGES else "en"


class Wizard(tk.Tk):
    def __init__(self, mode: str = "install", install_dir: Path | None = None):
        super().__init__()
        theme.apply(self, "light")
        self.c = theme.colors()
        self.configure(bg=self.c["bg"])
        self.geometry("680x560")
        self.minsize(640, 520)
        self._icon()
        self.mode = mode
        self.manifest = core.find_manifest(install_dir) if mode != "install" else None
        self.lang = self.manifest.language if self.manifest else system_language()
        set_lang(self.lang)
        self.gpu = ("unknown", "", 0)
        self.engine: Engine | None = None
        self.plan = Plan(install_dir=Path(core.DEFAULT_DIR), language=self.lang)
        self.body = ttk.Frame(self, padding=18)
        self.body.pack(fill="both", expand=True)
        self.protocol("WM_DELETE_WINDOW", self._close)
        threading.Thread(target=self._detect_gpu, daemon=True).start()
        self.after(50, self._ready)
        if mode == "uninstall":
            self.page_uninstall()
        elif mode == "repair":
            self.page_repair()
        else:
            self.page_language()

    def _ready(self) -> None:
        """Fenster steht: Startbild (PyInstaller-Splash) schließen, Fenster-Handle für 2. Start merken."""
        try:
            import pyi_splash  # type: ignore  # nur in der fertigen .exe vorhanden
            pyi_splash.close()
        except Exception:  # noqa: BLE001
            pass
        remember_window(self)
        self.lift()
        self.focus_force()

    def _icon(self) -> None:
        for cand in (Path(getattr(sys, "_MEIPASS", ".")) / "icon.ico", Path("build/icon.ico")):
            if cand.is_file() and core.IS_WINDOWS:
                try:
                    self.iconbitmap(str(cand))
                except tk.TclError:
                    pass
                break

    def _detect_gpu(self) -> None:
        self.gpu = core.detect_gpu()

    def _clear(self, title: str) -> ttk.Frame:
        for w in self.body.winfo_children():
            w.destroy()
        self.title(title)
        return self.body

    def _buttons(self, parent, *items: tuple[str, Callable, str]) -> ttk.Frame:
        bar = ttk.Frame(parent)
        bar.pack(side="bottom", fill="x", pady=(12, 0))
        for text, cmd, style in reversed(items):
            ttk.Button(bar, text=text, command=cmd, style=style or "TButton").pack(side="right", padx=(6, 0))
        return bar

    def _close(self) -> None:
        if self.engine is not None and not self.engine.finished and self.engine.error is None:
            if not messagebox.askyesno(st("title"), st("run.cancel_q"), parent=self):
                return
            self.engine.cancel.set()
            self.after(800, self.destroy)
            return
        self.destroy()

    # ---------------------------------------------------------------- 1 Sprache
    def page_language(self) -> None:
        f = self._clear(st("title"))
        ttk.Label(f, text="FM27 Face Generator", style="Head.TLabel", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(f, text=st("lang.head"), style="Head.TLabel").pack(anchor="w", pady=(12, 2))
        ttk.Label(f, text=st("lang.hint"), style="Hint.TLabel").pack(anchor="w", pady=(0, 6))
        codes = list(LANGUAGES)
        holder = ttk.Frame(f)
        holder.pack(fill="both", expand=True)
        lb = tk.Listbox(holder, height=len(codes), activestyle="dotbox", exportselection=False, bg=self.c["field"],
                        fg=self.c["fg"], selectbackground=self.c["accent"], selectforeground=self.c["accent_fg"],
                        highlightthickness=1, highlightbackground=self.c["border"], relief="flat",
                        font=("Segoe UI", 11) if core.IS_WINDOWS else None)
        for code in codes:
            lb.insert("end", LANGUAGES[code])
        sb = ttk.Scrollbar(holder, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=lambda a, b: (sb.set(a, b),
                                                  sb.pack(side="right", fill="y") if (float(a), float(b)) != (0.0, 1.0)
                                                  else sb.pack_forget()))
        lb.pack(side="left", fill="both", expand=True)
        note = ttk.Label(f, text=st("lang.ai"), style="Hint.TLabel")
        note.pack(anchor="w", pady=(6, 0))
        # Hinweis gleich in der angeklickten Sprache zeigen
        lb.bind("<<ListboxSelect>>", lambda _e: lb.curselection() and note.configure(
            text=st("lang.ai", lang=codes[lb.curselection()[0]])))
        idx = codes.index(self.lang) if self.lang in codes else 0
        lb.selection_set(idx)
        lb.see(idx)

        def pick(_e=None) -> None:
            sel = lb.curselection()
            if sel:
                self.lang = codes[sel[0]]
                set_lang(self.lang)
                self.plan.language = self.lang
                self.page_folder()
        lb.bind("<Double-Button-1>", pick)
        lb.bind("<Return>", pick)
        lb.focus_set()
        self._buttons(f, (st("btn.cancel"), self._close, ""), (st("btn.next"), pick, "Accent.TButton"))
        self._fit_height()

    def _fit_height(self) -> None:
        """Fenster so hoch machen, dass alles zu sehen ist (alle 20 Sprachen) – höchstens Bildschirmhöhe."""
        self.update_idletasks()
        need = self.body.winfo_reqheight() + 10
        h = max(560, min(need, self.winfo_screenheight() - 90))
        self.geometry(f"{max(680, self.winfo_width())}x{h}")

    # ---------------------------------------------------------------- 2 Ordner
    def page_folder(self) -> None:
        f = self._clear(st("title"))
        ttk.Label(f, text=st("dir.head"), style="Head.TLabel").pack(anchor="w")
        ttk.Label(f, text=st("dir.hint"), style="Hint.TLabel", wraplength=600, justify="left").pack(anchor="w",
                                                                                                    pady=(2, 8))
        row = ttk.Frame(f)
        row.pack(fill="x")
        var = tk.StringVar(value=str(self.plan.install_dir))
        ent = ttk.Entry(row, textvariable=var)
        ent.pack(side="left", fill="x", expand=True)

        def browse() -> None:
            d = filedialog.askdirectory(parent=self, initialdir=var.get() or "C:\\")
            if d:
                var.set(str(Path(d) / "FM27FaceGenerator") if not Path(d).name.lower().startswith("fm27") else d)
        ttk.Button(row, text=st("btn.browse"), command=browse).pack(side="left", padx=(6, 0))
        free = ttk.Label(f, style="Hint.TLabel")
        free.pack(anchor="w", pady=(4, 0))
        desk = tk.BooleanVar(value=self.plan.desktop)
        menu = tk.BooleanVar(value=self.plan.startmenu)
        ttk.Checkbutton(f, text=st("dir.desktop"), variable=desk).pack(anchor="w", pady=(12, 0))
        ttk.Checkbutton(f, text=st("dir.startmenu"), variable=menu).pack(anchor="w")
        gpu_lbl = ttk.Label(f, style="Hint.TLabel", wraplength=600, justify="left")
        gpu_lbl.pack(anchor="w", pady=(16, 0))
        err = ttk.Label(f, foreground="#c62828", wraplength=600, justify="left")
        err.pack(anchor="w", pady=(8, 0))

        def refresh(*_a) -> None:
            if not free.winfo_exists():
                return
            free.configure(text=st("dir.free", free=core.fmt_bytes(core.free_gb(var.get() or "C:\\") * 1024 ** 3),
                                   need=core.NEED_GB))
            gpu_lbl.configure(text=self._gpu_text())
        var.trace_add("write", refresh)
        refresh()
        self.after(1500, refresh)

        def nxt() -> None:
            path = var.get().strip()
            prob = core.path_problem(path)
            if prob:
                err.configure(text=st({"programfiles": "dir.err_pf", "nonascii": "dir.err_ascii",
                                       "empty": "dir.err_empty"}[prob]))
                return
            self.plan.install_dir = Path(path)
            self.plan.desktop, self.plan.startmenu = desk.get(), menu.get()
            self.page_forge()
        self._buttons(f, (st("btn.back"), self.page_language, ""), (st("btn.next"), nxt, "Accent.TButton"))

    def _gpu_text(self) -> str:
        kind, name, vram = self.gpu
        if kind == "nvidia":
            return st("gpu.nvidia", name=name, vram=f" ({vram / 1024:.0f} GB)" if vram else "")
        if kind == "other":
            return st("gpu.other", name=name)
        return st("gpu.unknown")

    # ---------------------------------------------------------------- 3 Forge
    def _credit_box(self, parent, keys: list[str]) -> None:
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=(10, 0))
        ttk.Label(box, text=st("credits.head"), style="Hint.TLabel").pack(anchor="w")
        for k in keys:
            c = core.credit(k)
            lic = c["license"]
            if lic == "non-commercial":
                lic = st("credits.nc")
            text = f"• {c['name']} – {st('credits.by')} {c['author']}" + (f" ({lic})" if lic else "")
            lbl = ttk.Label(box, text=text, style="Hint.TLabel", cursor="hand2")
            lbl.pack(anchor="w")
            link = ttk.Label(box, text="   " + c["url"], foreground=self.c["accent"], cursor="hand2")
            link.pack(anchor="w")
            for w in (lbl, link):
                w.bind("<Button-1>", lambda _e, u=c["url"]: __import__("webbrowser").open(u))

    def page_forge(self) -> None:
        f = self._clear(st("title"))
        ttk.Label(f, text=st("forge.head"), style="Head.TLabel").pack(anchor="w")
        kind = self.gpu[0]
        ttk.Label(f, text=self._gpu_text(), style="Hint.TLabel", wraplength=620, justify="left").pack(anchor="w",
                                                                                                      pady=(2, 6))
        text = st("forge.other_text") if kind == "other" else st("forge.text")
        ttk.Label(f, text=text, wraplength=620, justify="left").pack(anchor="w")
        self._credit_box(f, ["forge", "realvis", "faceid", "insightface"] + (["pollinations"] if kind != "nvidia"
                                                                             else []))
        err = ttk.Label(f, foreground="#c62828", wraplength=620, justify="left")
        err.pack(anchor="w", pady=(8, 0))

        def install() -> None:
            free = core.free_gb(self.plan.install_dir)
            if free < core.NEED_GB:
                err.configure(text=st("dir.err_space", free=core.fmt_bytes(free * 1024 ** 3), need=core.NEED_GB))
                return
            self.plan.mode, self.plan.forge, self.plan.forge_dir = "local", "install", None
            self.page_run()

        def have() -> None:
            d = filedialog.askdirectory(parent=self, title=st("forge.pick"))
            if not d:
                return
            root = core.find_forge_root(d)
            if root is None:
                from .forge import find_launcher
                root = Path(d) if find_launcher(d) else None
            if root is None:
                err.configure(text=st("forge.bad"))
                return
            self.plan.mode, self.plan.forge, self.plan.forge_dir = "local", "have", root
            self.page_run()

        def online() -> None:
            self.plan.mode, self.plan.forge = "online", "none"
            self.page_run()
        items: list[tuple[str, Callable, str]] = [(st("btn.back"), self.page_folder, "")]
        if kind == "other":
            items += [(st("forge.have"), have, ""), (st("forge.anyway"), install, ""),
                      (st("forge.online"), online, "Accent.TButton")]
        elif kind == "nvidia":
            items += [(st("forge.have"), have, ""), (st("forge.install"), install, "Accent.TButton")]
        else:
            items += [(st("forge.online"), online, ""), (st("forge.have"), have, ""),
                      (st("forge.install"), install, "Accent.TButton")]
        self._buttons(f, *items)

    # ---------------------------------------------------------------- Reparieren
    def page_repair(self) -> None:
        m = self.manifest
        if m is None:
            messagebox.showinfo(st("repair.title"), st("un.none"), parent=self)
            self.destroy()
            return
        self.plan = Plan(install_dir=Path(m.install_dir), language=m.language, mode=m.mode,
                         forge="install" if m.forge_ours else "have",
                         forge_dir=Path(m.forge_dir) if m.forge_dir else None, desktop=False, startmenu=False,
                         repair=True)
        self.page_run(st("repair.title"))

    # ---------------------------------------------------------------- 4 Einrichtung
    def page_run(self, title: str | None = None) -> None:
        f = self._clear(title or st("run.head"))
        ttk.Label(f, text=st("run.head"), style="Head.TLabel", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        self.total_lbl = ttk.Label(f, text=st("run.total_calc", pct=0))
        self.total_lbl.pack(anchor="w", pady=(6, 2))
        self.total_bar = ttk.Progressbar(f, mode="determinate", maximum=1000)
        self.total_bar.pack(fill="x")
        lst = ttk.Frame(f)
        lst.pack(fill="x", pady=(10, 0))
        lst.columnconfigure(1, weight=1)
        self.engine = Engine(self.plan)
        self.rows = {}
        for i, s in enumerate(self.engine.steps):
            sym = ttk.Label(lst, text="○", width=2)
            sym.grid(row=i * 2, column=0, sticky="w")
            ttk.Label(lst, text=st("step." + s.key)).grid(row=i * 2, column=1, columnspan=2, sticky="w")
            det = ttk.Label(lst, style="Hint.TLabel")  # unter dem Schritt, neben dem Balken
            bar = ttk.Progressbar(lst, mode="determinate", maximum=1000, length=260)
            self.rows[s.key] = (sym, det, bar, i * 2 + 1)
        self.credit_lbl = ttk.Label(f, style="Hint.TLabel", wraplength=620, justify="left")
        self.credit_lbl.pack(anchor="w", pady=(8, 0))
        self.log_box = tk.Text(f, height=8, wrap="none", bg=self.c["field"], fg=self.c["fg"], relief="flat",
                               font=("Consolas", 8) if core.IS_WINDOWS else None)
        self.log_shown = False

        def toggle() -> None:
            self.log_shown = not self.log_shown
            if self.log_shown:
                self.log_box.pack(fill="both", expand=True, pady=(6, 0))
            else:
                self.log_box.pack_forget()
            self.log_btn.configure(text=st("run.hide") if self.log_shown else st("run.log"))
        self.btnbar = self._buttons(f, (st("run.log"), toggle, ""), (st("btn.cancel"), self._close, ""))
        self.log_btn = next(w for w in self.btnbar.winfo_children() if w.cget("text") == st("run.log"))
        self.engine.start()
        self._poll()

    def _poll(self) -> None:
        e = self.engine
        if e is None or not self.total_bar.winfo_exists():
            return
        pct = int(e.overall() * 100)
        self.total_bar["value"] = e.overall() * 1000
        if e.finished:
            self.total_lbl.configure(text=st("run.total", pct=100, eta=core.fmt_duration(0)))
        elif e.known_rate() and time.monotonic() - e.t_start > 4:
            self.total_lbl.configure(text=st("run.total", pct=pct, eta=core.fmt_duration(e.remaining())))
        else:
            self.total_lbl.configure(text=st("run.total_calc", pct=pct))
        credits = []
        for s in e.steps:
            sym, det, bar, brow = self.rows[s.key]
            sym.configure(text={"wait": "○", "run": "◐", "done": "✓", "skip": "✓", "fail": "✗"}[s.status],
                          foreground={"done": "#2e7d32", "skip": "#2e7d32", "fail": "#c62828",
                                      "run": self.c["accent"]}.get(s.status, self.c["sub"]))
            if s.status == "run":
                if s.total_b and s.done_b:
                    rate = s.speed.rate()
                    eta = core.fmt_duration((s.total_b - s.done_b) / rate) if rate > 1 else "…"
                    det.configure(text=st("run.dl", done=core.fmt_bytes(s.done_b), total=core.fmt_bytes(s.total_b),
                                          speed=core.fmt_bytes(rate), eta=eta))
                else:
                    det.configure(text=f"{int(s.frac * 100)} % · " +
                                  st("run.elapsed", t=core.fmt_duration(time.monotonic() - s.t0)))
                bar.grid(row=brow, column=1, sticky="ew", pady=(0, 3))
                det.grid(row=brow, column=2, sticky="e", padx=(8, 0), pady=(0, 3))
                bar["value"] = s.frac * 1000
                if s.credit:
                    credits.append(core.credit_line(s.credit))
            else:
                det.configure(text="")
                det.grid_remove()
                bar.grid_remove()
        self.credit_lbl.configure(text="\n".join(dict.fromkeys(credits)))
        if self.log_shown:
            with e.lock:
                text = "\n".join(e.log)
            self.log_box.delete("1.0", "end")
            self.log_box.insert("end", text)
            self.log_box.see("end")
        if e.finished:
            self.page_done()
            return
        if e.error is not None:
            if e.error[0] == "cancel":
                self.destroy()
                return
            key, msg = e.error
            name = st("step." + key) if key not in ("?",) else "?"
            if e.download_failed is not None:
                self._download_help(e.download_failed)
            else:
                messagebox.showerror(st("title"), st("run.error", step=name, error=msg[:600]), parent=self)
            for w in self.btnbar.winfo_children():
                w.destroy()
            ttk.Button(self.btnbar, text=st("btn.retry"), style="Accent.TButton",
                       command=lambda: self.page_run(self.title())).pack(side="right", padx=(6, 0))
            ttk.Button(self.btnbar, text=st("btn.cancel"), command=self.destroy).pack(side="right")
            self.engine = None
            return
        self.after(250, self._poll)

    def _download_help(self, d: DownloadFailed) -> None:
        """Download scheitert (z. B. Virenscanner): Weg über den Browser anbieten – Datei in den Ordner legen,
        dann 'Erneut versuchen'; der Installer erkennt sie und überspringt den Download."""
        import webbrowser
        win = tk.Toplevel(self)
        win.title(st("dl.title"))
        win.transient(self)
        win.configure(bg=self.c["bg"])
        f = ttk.Frame(win, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=st("dl.head", name=d.name), style="Head.TLabel", wraplength=520,
                  justify="left").pack(anchor="w")
        ttk.Label(f, text=st("dl.text"), wraplength=520, justify="left").pack(anchor="w", pady=(6, 10))
        rows = ((st("dl.step1"), st("dl.browser"), lambda: webbrowser.open(d.url)),
                (st("dl.step2", file=d.target.name), st("dl.folder"),
                 lambda: (d.target.parent.mkdir(parents=True, exist_ok=True), core.open_folder(d.target.parent))))
        for text, btn, cmd in rows:
            r = ttk.Frame(f)
            r.pack(fill="x", pady=2)
            ttk.Label(r, text=text, wraplength=360, justify="left").pack(side="left", anchor="w")
            ttk.Button(r, text=btn, command=cmd).pack(side="right")
        ttk.Label(f, text=str(d.target.parent), style="Hint.TLabel", wraplength=520).pack(anchor="w", pady=(2, 0))
        ttk.Label(f, text=st("dl.step3"), wraplength=520, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(f, text=st("dl.error", error=str(d.cause)[:200]), style="Hint.TLabel", wraplength=520,
                  justify="left").pack(anchor="w", pady=(10, 0))

        def retry() -> None:
            win.destroy()
            self.page_run(self.title())
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(12, 0))
        ttk.Button(bar, text=st("btn.retry"), style="Accent.TButton", command=retry).pack(side="right")
        ttk.Button(bar, text=st("btn.cancel"), command=win.destroy).pack(side="right", padx=(0, 6))
        win.update_idletasks()
        win.geometry(f"+{self.winfo_rootx() + max(0, (self.winfo_width() - win.winfo_reqwidth()) // 2)}"
                     f"+{self.winfo_rooty() + max(0, (self.winfo_height() - win.winfo_reqheight()) // 3)}")
        win.grab_set()

    # ---------------------------------------------------------------- 5 Fertig
    def page_done(self) -> None:
        e = self.engine
        self.engine = None
        f = self._clear(st("title"))
        ttk.Label(f, text=st("done.head"), style="Head.TLabel", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(f, text=st("done.ok"), wraplength=620, justify="left").pack(anchor="w", pady=(8, 0))
        if self.plan.mode == "online":
            ttk.Label(f, text=st("done.online"), wraplength=620, justify="left").pack(anchor="w", pady=(6, 0))
        elif e is not None and not e.faceid_ok:
            ttk.Label(f, text=st("done.faceid_fail"), style="Hint.TLabel", wraplength=620,
                      justify="left").pack(anchor="w", pady=(6, 0))
        keys = ["pollinations"] if self.plan.mode == "online" else ["forge", "realvis", "faceid", "insightface"]
        if self.plan.forge == "install" and self.plan.mode == "local":
            keys.append("7zip")
        self._credit_box(f, keys)
        start = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text=st("done.start"), variable=start).pack(anchor="w", pady=(14, 0))

        def finish() -> None:
            exe = self.plan.install_dir / core.GENERATOR_SUB / core.GENERATOR_EXE
            if start.get() and exe.is_file():
                try:
                    core.launch_detached(exe)
                except OSError as exc:
                    messagebox.showerror(st("title"), str(exc), parent=self)
            self.destroy()
        self._buttons(f, (st("btn.finish"), finish, "Accent.TButton"))

    # ---------------------------------------------------------------- Deinstallieren
    def page_uninstall(self) -> None:
        f = self._clear(st("un.title"))
        m = self.manifest
        if m is None:
            ttk.Label(f, text=st("un.none")).pack(anchor="w")
            self._buttons(f, (st("btn.finish"), self.destroy, "Accent.TButton"))
            return
        ttk.Label(f, text=st("un.title"), style="Head.TLabel", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(f, text=st("un.text"), wraplength=620, justify="left").pack(anchor="w", pady=(8, 8))
        forge = tk.BooleanVar(value=False)
        sett = tk.BooleanVar(value=False)
        if m.forge_ours and m.forge_dir:
            ttk.Checkbutton(f, text=st("un.forge") + f"  ({m.forge_dir})", variable=forge).pack(anchor="w")
        elif m.mode == "local":
            ttk.Label(f, text=st("un.forge_ext"), style="Hint.TLabel").pack(anchor="w")
        ttk.Checkbutton(f, text=st("un.settings"), variable=sett).pack(anchor="w", pady=(4, 0))
        ttk.Label(f, text=st("un.keep"), style="Hint.TLabel", wraplength=620, justify="left").pack(anchor="w",
                                                                                                   pady=(12, 0))
        status = ttk.Label(f, wraplength=620, justify="left")
        status.pack(anchor="w", pady=(12, 0))
        bar = ttk.Progressbar(f, mode="determinate", maximum=100)
        result: dict = {}

        def work(rm_forge: bool, rm_settings: bool) -> None:  # Tk-Variablen nur im Hauptthread lesen
            result["failed"] = core.uninstall(m, rm_forge, rm_settings,
                                              lambda _what, p: result.__setitem__("p", p))
            self.delete_self_dir = Path(m.install_dir)
            result["done"] = True

        def poll() -> None:
            if not bar.winfo_exists():
                return
            bar["value"] = result.get("p", 0)
            if result.get("done"):
                bar.pack_forget()
                failed = result.get("failed") or []
                status.configure(text=st("un.failed", files="\n".join(failed[:8])) if failed else st("un.done"))
                for w in btns.winfo_children():
                    w.destroy()
                ttk.Button(btns, text=st("btn.finish"), style="Accent.TButton", command=self.destroy).pack(side="right")
                return
            self.after(200, poll)

        def go() -> None:
            for w in btns.winfo_children():
                w.configure(state="disabled")
            status.configure(text=st("un.busy"))
            bar.pack(fill="x", pady=(6, 0))
            threading.Thread(target=work, args=(forge.get(), sett.get()), daemon=True).start()
            poll()
        btns = self._buttons(f, (st("btn.cancel"), self.destroy, ""), (st("un.go"), go, "Danger.TButton"))


# ====================================================================================== Start
_MUTEX = None
_HWND_FILE = Path(os.environ.get("TEMP", "/tmp")) / "fm27_setup.hwnd"


def single_instance() -> bool:
    """Nur ein Setup-Fenster: beim 2. Start das vorhandene Fenster nach vorne holen und beenden."""
    global _MUTEX
    if not core.IS_WINDOWS:
        return True
    import ctypes
    k32 = ctypes.windll.kernel32
    _MUTEX = k32.CreateMutexW(None, False, "FM27FaceGeneratorSetup")
    if k32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return True
    try:
        hwnd = int(_HWND_FILE.read_text().strip())
        u32 = ctypes.windll.user32
        u32.ShowWindow(hwnd, 9)          # SW_RESTORE
        u32.SetForegroundWindow(hwnd)
    except (OSError, ValueError):
        pass
    try:
        import pyi_splash  # type: ignore
        pyi_splash.close()
    except Exception:  # noqa: BLE001
        pass
    return False


def remember_window(win: tk.Tk) -> None:
    if not core.IS_WINDOWS:
        return
    try:
        _HWND_FILE.write_text(str(int(win.wm_frame(), 16)))
    except (OSError, ValueError, tk.TclError):
        pass


def selftest() -> int:
    from . import faceid, forge  # noqa: F401 – werden erst beim Einrichten geladen: hier prüfen, dass sie im Paket sind
    ok = all(st("title", lang=c) for c in LANGUAGES)
    lite = "lite" in Path(sys.executable).name.lower()  # Wartungsprogramm hat den Generator nicht dabei
    if getattr(sys, "frozen", False) and not lite and core.payload_zip() is None:
        ok = False
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        try:
            import pyi_splash  # type: ignore
            pyi_splash.close()
        except Exception:  # noqa: BLE001
            pass
        sys.exit(selftest())
    if not single_instance():
        return  # läuft schon -> dessen Fenster wurde nach vorne geholt
    install_dir = next((Path(a.split("=", 1)[1]) for a in argv if a.startswith("--install-dir=")), None)
    mode = "uninstall" if "--uninstall" in argv else "repair" if "--repair" in argv else "install"
    w = Wizard(mode, install_dir)
    w.mainloop()
    target = getattr(w, "delete_self_dir", None)
    if target is not None:
        core.delete_self_later(Path(target))
    # Hart beenden: kein Hintergrund-Thread (Download, Forge-Test …) darf den Installer am Leben halten –
    # sonst bleibt seine .exe gesperrt und lässt sich nicht löschen.
    sys.stdout.flush() if sys.stdout else None
    os._exit(0)
