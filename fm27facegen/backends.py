"""Bild-KI-Anbindungen.

* Pollinations  – online, kostenlos, kein Konto nötig (optional API-Key für mehr Tempo)
* Stable Diffusion WebUI (AUTOMATIC1111 / Forge / reForge) – lokal & offline, braucht eigene GPU
"""

from __future__ import annotations

import base64
import io
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass
from typing import Callable

import requests
from PIL import Image

from .i18n import t
from .prompts import FacePrompt

USER_AGENT = "FM27-FaceGenerator/1.8.7.10"


class BackendError(RuntimeError):
    """Fehler mit verständlicher (deutscher) Meldung für die Oberfläche."""


@dataclass
class BackendSettings:
    backend: str = "Pollinations (online, kostenlos)"
    pollinations_url: str = "https://image.pollinations.ai/prompt/"
    pollinations_model: str = "flux"
    pollinations_token: str = ""
    sd_url: str = "http://127.0.0.1:7860"
    sd_steps: int = 30
    sd_cfg: float = 5.0
    sd_sampler: str = "DPM++ 2M SDE"
    sd_scheduler: str = "Karras"
    gen_size: int = 768
    sd_fast: bool = False          # Schnell-Modus für Lightning-Modelle (Euler, 1 Rechenschritt je Schritt)
    faceid: bool = False           # Gesichts-Erweiterung (IP-Adapter FaceID) beim Altern nutzen
    faceid_weight: float = 0.6
    timeout: int = 180


def plain_prompt(text: str) -> str:
    """Gewichtungen wie '(tattoo on the neck:1.35)' versteht nur Stable Diffusion – für andere Dienste entfernen."""
    import re
    return re.sub(r"\(([^():]+):[0-9.]+\)", r"\1", text)


def _b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _open_image(data: bytes, where: str) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        return img.convert("RGB")
    except Exception as exc:  # noqa: BLE001
        snippet = data[:200].decode("utf-8", "replace")
        raise BackendError(t("be.invalid_image", where=where, snippet=snippet)) from exc


FREE_INTERVAL = 46.0  # Pollinations ohne Key: 1 Bild alle 45 Sekunden pro IP-Adresse
_last_request = 0.0
_pace_lock = threading.Lock()


class PollinationsBackend:
    name = "Pollinations (online, kostenlos)"
    supports_img2img = False

    def __init__(self, settings: BackendSettings, session: requests.Session | None = None):
        self.s = settings
        self.http = session or requests.Session()
        self.cancel_event: threading.Event | None = None   # vom Generator gesetzt (Abbrechen)
        self.status_cb: Callable[[str], None] | None = None  # Statusmeldungen für die Oberfläche
        self.free_interval = FREE_INTERVAL

    @property
    def watermark_strip(self) -> float:
        """Ohne Key setzt Pollinations unten rechts ein Wasserzeichen -> diesen Streifen abschneiden."""
        return 0.0 if self.s.pollinations_token.strip() else 0.09

    # -------------------------------------------------------------- Warten
    def _status(self, msg: str) -> None:
        if self.status_cb:
            try:
                self.status_cb(msg)
            except Exception:  # noqa: BLE001
                pass

    def _wait(self, seconds: float, why: str) -> None:
        end = time.monotonic() + seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            self._status(t("be.left", why=why, s=int(left + 0.99)))
            if self.cancel_event is not None:
                if self.cancel_event.wait(min(1.0, left)):
                    raise BackendError(t("be.cancelled"))
            else:
                time.sleep(min(1.0, left))

    def _pace(self) -> None:
        """Ohne API-Key automatisch das Gratis-Limit einhalten, statt abgelehnt zu werden."""
        global _last_request
        if self.s.pollinations_token.strip():
            return
        with _pace_lock:
            wait = _last_request + self.free_interval - time.monotonic()
        if wait > 0:
            self._wait(wait, t("be.free_wait"))
        with _pace_lock:
            _last_request = time.monotonic()

    @staticmethod
    def _retry_seconds(r: requests.Response, default: float) -> float:
        header = r.headers.get("Retry-After", "")
        if header.strip().isdigit():
            return float(header) + 1
        m = re.search(r"[Rr]etry after (\d+)", r.text or "")
        return float(m.group(1)) + 2 if m else default

    # -------------------------------------------------------------- Erzeugen
    def generate(self, fp: FacePrompt) -> Image.Image:
        base = self.s.pollinations_url.rstrip("/") + "/"
        url = base + urllib.parse.quote(plain_prompt(fp.prompt), safe="")
        params = {
            "width": self.s.gen_size,
            "height": self.s.gen_size,
            "seed": fp.seed,
            "model": self.s.pollinations_model or "flux",
            "nologo": "true",
            "private": "true",
            "enhance": "false",
            "negative_prompt": fp.negative,
        }
        headers = {"User-Agent": USER_AGENT}
        token = self.s.pollinations_token.strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
            params["token"] = token

        last_err = ""
        for attempt in range(6):
            self._pace()
            self._status(t("be.generating"))
            try:
                r = self.http.get(url, params=params, headers=headers, timeout=self.s.timeout)
            except requests.RequestException as exc:
                last_err = f"Verbindungsfehler: {exc}"
                self._wait(5 * (attempt + 1), t("be.conn_retry"))
                continue
            if r.status_code == 200:
                return _open_image(r.content, "Pollinations")
            limit_hit = r.status_code == 429 or (r.status_code == 402 and "LIMIT" in (r.text or "").upper())
            if limit_hit:
                last_err = f"HTTP {r.status_code}: Limit erreicht"
                self._wait(self._retry_seconds(r, FREE_INTERVAL), t("be.limit"))
                continue
            if r.status_code in (500, 502, 503, 504):
                last_err = f"HTTP {r.status_code} (Server ausgelastet)"
                self._wait(min(10 * (attempt + 1), 60), t("be.busy"))
                continue
            if r.status_code in (401, 402, 403):
                raise BackendError(
                    t("be.rejected", code=r.status_code)
                    + (t("be.check_key") if token else t("be.get_key"))
                    + t("be.answer", text=r.text[:200])
                )
            raise BackendError(f"Pollinations: HTTP {r.status_code}: {r.text[:200]}")
        raise BackendError(t("be.no_image", err=last_err))


FAST_MODEL_TAGS = ("lightning", "turbo", "hyper", "lcm", "dmd")
FAST_PRESET = {"steps": 6, "cfg_scale": 1.5, "sampler_name": "DPM++ SDE", "scheduler": "Karras"}
# Schnell-Modus: 'DPM++ SDE' rechnet jeden Schritt doppelt – 'Euler' + 'SGM Uniform' (Empfehlung für
# SDXL-Lightning) braucht pro Schritt nur eine Rechnung, das KI-Bild ist damit etwa doppelt so schnell.
TURBO_PRESET = {"steps": 6, "cfg_scale": 1.5, "sampler_name": "Euler", "scheduler": "SGM Uniform"}
# Bilder mit Tattoo: bei CFG 1,5 folgt ein Lightning-Modell dem Prompt kaum – Details wie Tattoos fallen weg.
# Etwas höher (mehr gilt bei Lightning als überzeichnet) + 2 Schritte mehr, kostet kaum Zeit.
TATTOO_CFG = 2.3
TATTOO_STEPS = 8
TATTOO_LORA_WEIGHT = 0.7  # eigenes Tattoo-LoRA (Dateiname enthält "tattoo") in models\Lora wird automatisch genutzt


def is_fast_model(model_name: str) -> bool:
    """Schnell-Modelle (z. B. 'RealVisXL_V5.0_Lightning') brauchen nur ~6 Schritte und CFG 1–2."""
    name = (model_name or "").lower()
    return any(tag in name for tag in FAST_MODEL_TAGS)


class StableDiffusionWebUIBackend:
    name = "Lokal: Stable Diffusion WebUI (A1111/Forge)"
    supports_img2img = True
    supports_faceid = True

    def __init__(self, settings: BackendSettings, session: requests.Session | None = None):
        self.s = settings
        self.http = session or requests.Session()
        self._model: str | None = None  # aktives Modell in der WebUI (einmal abgefragt)
        self.progress_cb: Callable[[float], None] | None = None  # echter Fortschritt 0..1 (für den Ladebalken)
        self._faceid: tuple[str, str] | None = None  # (ControlNet-Modell, LoRA-Name) – einmal abgefragt
        self.faceid_error = ""                        # letzter Fehler der Gesichts-Erweiterung (Hinweis)
        self._tattoo_lora: str | None = None          # Name eines Tattoo-LoRAs in Forge ("" = keins)

    def _active_model(self) -> str:
        if self._model is None:
            try:
                r = self.http.get(self.s.sd_url.rstrip("/") + "/sdapi/v1/options", timeout=8)
                self._model = str(r.json().get("sd_model_checkpoint", "") or "") if r.status_code == 200 else ""
            except Exception:  # noqa: BLE001
                self._model = ""
        return self._model

    def generate(self, fp: FacePrompt) -> Image.Image:
        return self._call("txt2img", fp)

    def face_txt2img(self, fp: FacePrompt, face_ref: Image.Image, face_weight: float) -> Image.Image | None:
        """Neues Bild (txt2img) im Zielalter, die Person kommt über die Gesichts-Erweiterung (FaceID).
        So darf das Modell das Gesicht wirklich älter zeichnen – bei img2img werden Form und Proportionen des
        Ausgangsbildes mitgenommen. None = Erweiterung aus/nicht installiert/fehlgeschlagen (-> img2img)."""
        if not self.s.faceid:
            return None
        model, lora = self._faceid_models()
        if not model:
            self.faceid_error = ("Forge meldet kein FaceID-Modell (ControlNet-Liste). Forge nach dem Download neu "
                                 "starten; die Datei muss in models\\ControlNet liegen.")
            return None
        from . import faceid
        unit = faceid.controlnet_unit(model, _b64(face_ref.convert("RGB")), face_weight)
        fp_face = fp
        if lora:
            fp_face = FacePrompt(prompt=fp.prompt + f", <lora:{lora}:{faceid.LORA_WEIGHT}>",
                                 negative=fp.negative, seed=fp.seed, meta=fp.meta)
        try:
            out = self._call("txt2img", fp_face, {"alwayson_scripts": {"ControlNet": {"args": [unit]}}})
        except BackendError as exc:
            self.faceid_error = str(exc)[:300]
            self._faceid = ("", "")
            return None
        self.last_settings += f" + FaceID {face_weight:.2f} (neu gezeichnet)"
        return out

    def _tattoo_lora_name(self) -> str:
        if self._tattoo_lora is None:
            self._tattoo_lora = ""
            try:
                r = self.http.get(self.s.sd_url.rstrip("/") + "/sdapi/v1/loras", timeout=10)
                if r.status_code == 200:
                    self._tattoo_lora = next((str(x.get("name", "")) for x in r.json()
                                              if "tattoo" in str(x.get("name", "")).lower()), "")
            except Exception:  # noqa: BLE001
                pass
        return self._tattoo_lora

    def img2img(self, fp: FacePrompt, init: Image.Image, strength: float = 0.5,
                face_ref: Image.Image | None = None, face_weight: float | None = None,
                strength_faceid: float | None = None, full_steps: bool = False) -> Image.Image:
        """Erzeugt das Bild ausgehend von einem vorhandenen Gesicht (für Alterungs-Sets).
        face_ref: Ausgangsgesicht für die Gesichts-Erweiterung (IP-Adapter FaceID), falls eingeschaltet."""
        extra = {"init_images": [_b64(init.convert("RGB").resize((self.s.gen_size, self.s.gen_size)))],
                 "denoising_strength": strength, "_full_steps": full_steps}
        model, lora = self._faceid_models() if (self.s.faceid and face_ref is not None) else ("", "")
        if model:
            from . import faceid
            unit = faceid.controlnet_unit(model, _b64(face_ref.convert("RGB")), face_weight or self.s.faceid_weight)
            with_face = dict(extra, alwayson_scripts={"ControlNet": {"args": [unit]}})
            if strength_faceid:
                with_face["denoising_strength"] = strength_faceid
            fp_face = fp
            if lora:
                fp_face = FacePrompt(prompt=fp.prompt + f", <lora:{lora}:{faceid.LORA_WEIGHT}>",
                                     negative=fp.negative, seed=fp.seed, meta=fp.meta)
            try:
                out = self._call("img2img", fp_face, with_face)
                self.last_settings += f" + FaceID {face_weight or self.s.faceid_weight:.2f}"
                return out
            except BackendError as exc:
                # Gesichts-Erweiterung klappt nicht (z. B. InsightFace fehlt in Forge) -> ohne weiter
                self.faceid_error = str(exc)[:300]
                self._faceid = ("", "")
                out = self._call("img2img", fp, extra)
                self.last_settings += " (FaceID fehlgeschlagen)"
                return out
        if self.s.faceid and face_ref is not None:
            out = self._call("img2img", fp, extra)
            self.last_settings += " (FaceID nicht gefunden)"
            self.faceid_error = ("Forge meldet kein FaceID-Modell (ControlNet-Liste). Forge nach dem Download neu "
                                 "starten; die Datei muss in models\\ControlNet liegen.")
            return out
        return self._call("img2img", fp, extra)

    def _faceid_models(self) -> tuple[str, str]:
        """FaceID-Modell aus Forges ControlNet-Liste und passende LoRA (leer = nicht installiert)."""
        if self._faceid is None:
            base = self.s.sd_url.rstrip("/")
            model = lora = ""
            try:
                self.http.post(base + "/sdapi/v1/refresh-loras", timeout=20)
                r = self.http.get(base + "/controlnet/model_list?update=true", timeout=10)
                if r.status_code == 200:
                    model = next((m for m in r.json().get("model_list", []) if "faceid" in str(m).lower()), "")
                r = self.http.get(base + "/sdapi/v1/loras", timeout=10)
                if r.status_code == 200:
                    lora = next((x.get("name", "") for x in r.json() if "faceid" in str(x.get("name", "")).lower()),
                                "")
            except Exception:  # noqa: BLE001
                pass
            self._faceid = (model, lora)
        return self._faceid

    def describe(self, img: Image.Image) -> tuple[str, str]:
        """Bildbeschreibung durch Forge: (CLIP-Satz, DeepBooru-Stichworte) – beides darf leer sein."""
        url = self.s.sd_url.rstrip("/") + "/sdapi/v1/interrogate"
        data = _b64(img.convert("RGB"))
        out = []
        for model in ("clip", "deepdanbooru"):
            try:
                r = self.http.post(url, json={"image": data, "model": model}, timeout=max(self.s.timeout, 300))
                out.append(str(r.json().get("caption", "")) if r.status_code == 200 else "")
            except Exception:  # noqa: BLE001
                out.append("")
        return out[0], out[1]

    def _call(self, mode: str, fp: FacePrompt, extra: dict | None = None) -> Image.Image:
        url = self.s.sd_url.rstrip("/") + f"/sdapi/v1/{mode}"
        payload = {
            "prompt": fp.prompt,
            "negative_prompt": fp.negative,
            "seed": fp.seed,
            "width": self.s.gen_size,
            "height": self.s.gen_size,
            "steps": self.s.sd_steps,
            "cfg_scale": self.s.sd_cfg,
            "sampler_name": self.s.sd_sampler,
            "scheduler": self.s.sd_scheduler,
            "batch_size": 1,
            "n_iter": 1,
            "restore_faces": False,
        }
        # Lightning/Turbo-Modelle mit normalen Werten (30 Schritte, CFG 5) ergeben überzeichnete Bilder
        if is_fast_model(self._active_model()):
            if self.s.sd_fast:
                payload.update(TURBO_PRESET)
            elif self.s.sd_steps > 12:
                payload.update(FAST_PRESET)
        tattoo = bool((fp.meta or {}).get("tattoo"))
        if tattoo:
            if is_fast_model(self._active_model()):
                payload["cfg_scale"] = max(float(payload["cfg_scale"]), TATTOO_CFG)
                payload["steps"] = max(int(payload["steps"]), TATTOO_STEPS)
            # 'text'/'logo' im Negativ-Prompt unterdrückt bei höherem CFG auch Schrift-Tattoos
            payload["negative_prompt"] = payload["negative_prompt"].replace("text, ", "")
            lora = self._tattoo_lora_name()
            if lora:
                payload["prompt"] += f", <lora:{lora}:{TATTOO_LORA_WEIGHT}>"
        extra = dict(extra or {})
        full_steps = extra.pop("_full_steps", False)
        payload.update(extra)
        if mode == "img2img" and full_steps and payload.get("denoising_strength"):
            want = payload["steps"]
            payload["steps"] = min(40, max(want, round(want / max(0.2, float(payload["denoising_strength"])))))
        self.last_settings = (f"{mode} {payload['width']}px {payload['steps']} Schritte "
                              + (f"Stärke {payload['denoising_strength']:.2f} " if mode == "img2img" else "")
                              + f"{payload['sampler_name']}/{payload.get('scheduler', '')} CFG {payload['cfg_scale']}"
                              + (" Tattoo" + (f"-LoRA {self._tattoo_lora}" if self._tattoo_lora else "")
                                 if tattoo else ""))
        stop = threading.Event()
        if self.progress_cb:
            threading.Thread(target=self._poll_progress, args=(stop,), daemon=True).start()
        try:
            try:
                r = self.http.post(url, json=payload, timeout=self.s.timeout)
            except requests.RequestException as exc:
                raise BackendError(t("be.sd_unreachable", url=self.s.sd_url)) from exc
            if r.status_code == 422 and "scheduler" in r.text:
                payload.pop("scheduler", None)
                r = self.http.post(url, json=payload, timeout=self.s.timeout)
        finally:
            stop.set()
        if r.status_code != 200:
            raise BackendError(f"Stable Diffusion WebUI: HTTP {r.status_code}: {r.text[:200]}")
        try:
            b64 = r.json()["images"][0]
        except Exception as exc:  # noqa: BLE001
            raise BackendError(t("be.unexpected")) from exc
        if "," in b64[:100]:
            b64 = b64.split(",", 1)[1]
        return _open_image(base64.b64decode(b64), "Stable Diffusion WebUI")


    def _poll_progress(self, stop: threading.Event) -> None:
        """Fragt während der Erzeugung den echten Fortschritt der WebUI ab (/sdapi/v1/progress)."""
        url = self.s.sd_url.rstrip("/") + "/sdapi/v1/progress?skip_current_image=true"
        while not stop.wait(0.5):
            try:
                r = requests.get(url, timeout=3)  # eigene Verbindung, die Haupt-Anfrage läuft parallel
                if r.status_code == 200:
                    value = float(r.json().get("progress", 0) or 0)
                    if self.progress_cb and 0 < value <= 1:
                        self.progress_cb(value)
            except Exception:  # noqa: BLE001 – Fortschritt ist nur Anzeige
                pass


def check_sd_webui(settings: BackendSettings, session: requests.Session | None = None) -> dict:
    """Prüft die Verbindung zur lokalen WebUI. Gibt {'model': aktives Modell, 'models': [...]} zurück."""
    http = session or requests.Session()
    base = settings.sd_url.rstrip("/")
    try:
        r = http.get(base + "/sdapi/v1/options", timeout=8)
    except requests.RequestException as exc:
        raise BackendError(t("be.no_conn", url=settings.sd_url)) from exc
    if r.status_code == 404:
        raise BackendError(t("be.no_api"))
    if r.status_code != 200:
        raise BackendError(t("be.webui_http", code=r.status_code, text=r.text[:200]))
    model = str(r.json().get("sd_model_checkpoint", "") or "")
    models: list[str] = []
    try:
        m = http.get(base + "/sdapi/v1/sd-models", timeout=8)
        if m.status_code == 200:
            models = [str(x.get("model_name") or x.get("title")) for x in m.json()]
    except requests.RequestException:
        pass
    return {"model": model, "models": models, "fast": is_fast_model(model)}


BACKENDS = {
    PollinationsBackend.name: PollinationsBackend,
    StableDiffusionWebUIBackend.name: StableDiffusionWebUIBackend,
}


def make_backend(settings: BackendSettings):
    cls = BACKENDS.get(settings.backend, PollinationsBackend)
    return cls(settings)
