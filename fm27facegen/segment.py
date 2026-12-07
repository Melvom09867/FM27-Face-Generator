"""KI-Freistellung (Person vom Hintergrund trennen) für den FM-Cut-out-Look.

Verwendet das Modell ``IS-Net`` (isnet-general-use, ONNX-Format, über das Open-Source-Projekt rembg), ausgeführt
direkt mit OpenCV – keine zusätzliche Bibliothek nötig. Es arbeitet mit 1024 px (das frühere u2net_human_seg nur mit
320 px) und folgt Haaren deshalb viel genauer – das alte Modell legte eine graue "Haube" um den Kopf.
Das Modell (~170 MB) wird beim ersten Freistellen einmalig heruntergeladen und unter
``%APPDATA%\\FM27FaceGenerator\\models`` gespeichert. Ist nur das alte Modell vorhanden, wird es weiter genutzt.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from .i18n import t

try:
    import cv2
except Exception:  # noqa: BLE001
    cv2 = None

MODEL_NAME = "isnet-general-use.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
MODEL_SIZE_MB = 171
MODEL_INPUT = 1024
OLD_MODEL_NAME = "u2net_human_seg.onnx"   # bis 1.8.8: Ersatz, falls IS-Net (noch) fehlt

_net = None
_lock = threading.Lock()


def models_dir() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) / "FM27FaceGenerator" if base else Path.home() / ".fm27facegenerator"
    return root / "models"


def model_path() -> Path:
    return models_dir() / MODEL_NAME


def model_available() -> bool:
    return model_path().exists() or (models_dir() / OLD_MODEL_NAME).exists()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model(status: Callable[[str], None] | None = None) -> bool:
    """Lädt das Modell herunter, falls es fehlt. Gibt True zurück, wenn es danach verfügbar ist."""
    path = model_path()
    if path.exists():
        return True
    global _net
    _net = None  # nach dem Download das neue Modell laden (statt eines evtl. geladenen alten)
    import requests  # erst hier, damit die Bildverarbeitung auch ohne Netzwerk-Import läuft

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    say = status or (lambda _m: None)
    try:
        with requests.get(MODEL_URL, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length", 0)) or MODEL_SIZE_MB * 1024 * 1024
            done = 0
            with tmp.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    done += len(chunk)
                    say(t("seg.download", pct=done * 100 // total, done=done >> 20, total=total >> 20))
        if _sha256(tmp) != MODEL_SHA256:
            tmp.unlink(missing_ok=True)
            say(t("seg.corrupt"))
            return False
        tmp.replace(path)
        return True
    except Exception as exc:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        say(t("seg.failed", e=exc))
        return False


_net_kind = ""


def _get_net():
    global _net, _net_kind
    with _lock:
        if _net is None and cv2 is not None:
            if model_path().exists():
                _net, _net_kind = cv2.dnn.readNetFromONNX(str(model_path())), "isnet"
            elif (models_dir() / OLD_MODEL_NAME).exists():
                _net, _net_kind = cv2.dnn.readNetFromONNX(str(models_dir() / OLD_MODEL_NAME)), "u2net"
        return _net


def mask_kind() -> str | None:
    """Welches Freistellmodell geladen ist: "isnet", "u2net" oder None."""
    _get_net()
    return _net_kind if _net is not None else None


def person_mask(img: Image.Image) -> Image.Image | None:
    """Alpha-Maske (L, 0–255) der Person oder None, wenn das Modell nicht verfügbar ist."""
    net = _get_net()
    if net is None:
        return None
    rgb = img.convert("RGB")
    if _net_kind == "isnet":
        a = np.asarray(rgb.resize((MODEL_INPUT, MODEL_INPUT), Image.Resampling.BILINEAR)).astype(np.float32) / 255.0
        a = a - 0.5                      # IS-Net: Mittelwert 0,5 / Streuung 1
    else:
        a = np.asarray(rgb.resize((320, 320), Image.Resampling.BICUBIC)).astype(np.float32) / 255.0
        a = (a - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    blob = a.transpose(2, 0, 1)[None].astype(np.float32)
    with _lock:  # cv2.dnn-Netze sind nicht thread-sicher
        net.setInput(blob)
        if _net_kind == "isnet":
            # mehrere Ausgänge (Zwischenstufen) – der erste ist die fertige Maske
            out = net.forward(net.getUnconnectedOutLayersNames()[0])
        else:
            out = net.forward()
    pred = out.reshape(out.shape[-2], out.shape[-1])
    pred = (pred - pred.min()) / (pred.max() - pred.min() + 1e-8)
    # Kanten straffen: Halbtransparenz nur in einem schmalen Übergang behalten
    pred = np.clip((pred - 0.15) / 0.7, 0.0, 1.0)
    mask = Image.fromarray((pred * 255).astype(np.uint8)).resize(rgb.size, Image.Resampling.BILINEAR)
    return mask
