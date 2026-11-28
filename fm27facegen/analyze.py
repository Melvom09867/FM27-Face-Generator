"""Fremde Bilder (nicht vom Generator) für die Alterung vorbereiten.

Fakten (Alter, Nationalität, 2. Nationalität, Persönlichkeit) kommen aus dem FM-Export – die kann man
einem Gesicht nicht ansehen. Aus dem Bild selbst kommen Geschlecht, Haare/Merkmale (Bildbeschreibung von
Forge) und der Hautton (gemessen). Alter nur als Schätzung, wenn der Spieler nicht im Export steht.
"""
from __future__ import annotations

import copy
import math
import random
import re
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .prompts import AUTO, NO_SECOND, FaceOptions

try:
    import cv2
except Exception:  # noqa: BLE001
    cv2 = None

# Quelle einer Angabe – wird im Bestätigungsfenster angezeigt
SRC_FM, SRC_IMAGE, SRC_GUESS, SRC_SETTINGS = "fm", "image", "guess", "settings"


@dataclass
class Analysis:
    age: int = 18
    gender: str = "Männlich"
    country: str = ""
    country2: str = NO_SECOND
    personality: str | None = None
    hair: str = ""              # z. B. "curly black hair with blonde tips"
    look: str = ""              # z. B. "olive tan skin, thick dark eyebrows"
    caption: str = ""           # Rohtext der Bildbeschreibung (zur Info)
    src: dict = field(default_factory=dict)  # Feld -> SRC_*


# ---------------------------------------------------------------------------
# Bildausschnitt: quadratisch um das Gesicht (img2img verzerrt sonst Hochformat-Fotos)
# ---------------------------------------------------------------------------
def prepare_base(img: Image.Image) -> Image.Image:
    """Vorlage für die Alterung. Fertige Porträts (z. B. FaceDrop/Facepacks, fast quadratisch) bleiben komplett,
    wie sie sind. Nur Hoch-/Querformat-Fotos werden quadratisch um das Gesicht zugeschnitten – immer innerhalb
    des Bildes (nie gestreckt oder mit Randpixeln aufgefüllt)."""
    from .generator import as_init_image
    from .imaging import detect_face
    rgb = as_init_image(img)
    w, h = rgb.size
    if 0.85 <= w / h <= 1.18:
        side = max(w, h)
        if w == h:
            return rgb
        canvas = Image.new("RGB", (side, side), (200, 200, 200))
        canvas.paste(rgb, ((side - w) // 2, side - h))
        return canvas
    side = min(w, h)
    face = detect_face(rgb)
    if face is None:
        cx, cy = w / 2, h / 2
    else:
        fx, fy, fw, fh = face
        cx, cy = fx + fw / 2, fy + fh / 2 + fh * 0.12
    left = int(round(min(max(cx - side / 2, 0), w - side)))
    top = int(round(min(max(cy - side / 2, 0), h - side)))
    return rgb.crop((left, top, left + side, top + side))


# ---------------------------------------------------------------------------
# Hautton messen (ITA-Winkel im Lab-Farbraum, Wangen/Stirn ohne Augen und Mund)
# ---------------------------------------------------------------------------
SKIN_TEXTS = [(55, "very fair skin"), (41, "fair skin"), (28, "light olive skin"), (10, "olive tan skin"),
              (-30, "brown skin"), (-999, "dark brown skin")]


def skin_tone(img: Image.Image) -> str:
    from .imaging import detect_face
    if cv2 is None:
        return ""
    rgb = as_rgb = img.convert("RGB")
    face = detect_face(as_rgb)
    if face is None:
        return ""
    fx, fy, fw, fh = face
    arr = np.asarray(rgb)
    patches = [arr[fy + int(fh * 0.50): fy + int(fh * 0.68), fx + int(fw * 0.15): fx + int(fw * 0.35)],
               arr[fy + int(fh * 0.50): fy + int(fh * 0.68), fx + int(fw * 0.65): fx + int(fw * 0.85)],
               arr[fy + int(fh * 0.12): fy + int(fh * 0.25), fx + int(fw * 0.35): fx + int(fw * 0.65)]]
    px = np.concatenate([p.reshape(-1, 3) for p in patches if p.size])
    if len(px) < 30:
        return ""
    lab = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(float)
    L = np.median(lab[:, 0]) * 100 / 255
    b = np.median(lab[:, 2]) - 128
    ita = math.degrees(math.atan2(L - 50, b if abs(b) > 1e-3 else 1e-3))
    return next(text for limit, text in SKIN_TEXTS if ita > limit)


def hair_color(img: Image.Image) -> str:
    """Haarfarbe aus dem Bereich über der Stirn messen, z. B. 'black' oder 'dark brown … with blonde tips'."""
    from .imaging import detect_face
    if cv2 is None:
        return ""
    rgb = img.convert("RGB")
    face = detect_face(rgb)
    if face is None:
        return ""
    fx, fy, fw, fh = face
    arr = np.asarray(rgb)
    y0, y1 = max(0, fy - int(fh * 0.35)), max(0, fy + int(fh * 0.02))
    x0, x1 = max(0, fx + int(fw * 0.12)), fx + int(fw * 0.88)
    px = arr[y0:y1, x0:x1].reshape(-1, 3).astype(int)
    if len(px) < 40:
        return ""
    px = px[np.abs(px - 200).max(1) > 12]  # grauen Ersatz-Hintergrund (transparente Bilder) auslassen
    if len(px) < 40:
        return ""
    lab = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(float)
    L = lab[:, 0] * 100 / 255
    b = lab[:, 2] - 128
    dark = L <= np.percentile(L, 60)
    Lm, bm = float(np.median(L[dark])), float(np.median(b[dark]))
    if Lm < 22:
        main = "black"
    elif Lm < 34:
        main = "dark brown"
    elif Lm < 48:
        main = "brown"
    elif bm < 8 and Lm > 55:
        main = "grey"
    elif Lm < 60:
        main = "light brown"
    else:
        main = "blonde"
    hi = L >= np.percentile(L, 88)
    if main in ("black", "dark brown", "brown") and float(np.median(L[hi])) - Lm > 35 and float(np.median(b[hi])) > 14 \
            and hi.mean() > 0.06:
        return f"{main} hair with blonde tips"
    return f"{main} hair"


# ---------------------------------------------------------------------------
# Bildbeschreibung (Forge: CLIP-Text und, falls vorhanden, DeepBooru-Stichworte) auswerten
# ---------------------------------------------------------------------------
_FEMALE = re.compile(r"\b(woman|women|girl|female|lady|1girl)\b")
_MALE = re.compile(r"\b(man|men|boy|male|guy|1boy|male focus)\b")
_AGE_WORDS = [(r"\b(child|kid)\b", 13), (r"\b(teen|teenage|teenager|boy|girl)\b", 17), (r"\byoung (man|woman)\b", 21),
              (r"\b(middle[- ]aged)\b", 40), (r"\b(old|elderly|senior)\b", 60), (r"\b(man|woman)\b", 27)]
_STOP = {"a", "an", "the", "with", "and", "of", "his", "her", "man", "woman", "boy", "girl", "person", "guy",
         "young", "teenage", "teen", "old", "player", "footballer", "close", "up", "photo", "portrait", "has", "who",
         "is", "in", "on", "smiling", "wearing"}
_HAIR_COLORS = ("black", "dark brown", "brown", "light brown", "blonde", "blond", "red", "ginger", "auburn",
                "grey", "gray", "white", "silver", "dyed")
_HAIR_TAGS_KEEP = ("hair", "beard", "stubble", "mustache", "moustache", "goatee", "sideburns", "undercut",
                   "fade", "dreadlocks", "braid", "cornrows", "afro", "bald", "buzz cut", "earring", "freckles",
                   "eyebrows", "mole")
_HAIR_TAGS_SKIP = ("hair ornament", "hairband", "hairclip", "hair between eyes", "hair over", "hair intakes",
                   "hair flaps", "sidelocks", "ahoge", "hair bun ornament")


def parse_caption(caption: str, tags: str = "") -> dict:
    """Aus 'a close up of a man with curly hair, …' + 'black hair, curly hair, blonde hair, …'
    -> {'gender': 'Männlich', 'age': 21, 'hair': 'curly black hair with blonde highlights', 'look': '…'}"""
    text = (caption or "").lower()
    first = text.split(",")[0]
    tag_list = [x.strip().replace("_", " ") for x in (tags or "").lower().split(",") if x.strip()]
    out: dict = {}
    both = first + " " + " ".join(tag_list)
    f, m = bool(_FEMALE.search(both)), bool(_MALE.search(both))
    if f != m:
        out["gender"] = "Weiblich" if f else "Männlich"
    for pattern, age in _AGE_WORDS:
        if re.search(pattern, first):
            out["age"] = age
            break

    # Haare: Stichworte bevorzugt (genauer), sonst Phrasen aus dem Satz
    hair_tags = [x for x in tag_list if any(k in x for k in _HAIR_TAGS_KEEP)
                 and not any(s in x for s in _HAIR_TAGS_SKIP)]
    colors = [c for c in _HAIR_COLORS if any(x == f"{c} hair" for x in hair_tags)]
    shapes = [x.replace(" hair", "") for x in hair_tags if x.endswith(" hair") and x.replace(" hair", "")
              not in _HAIR_COLORS and x not in ("multicolored hair", "two-tone hair", "streaked hair")]
    two_tone = any(x in hair_tags for x in ("multicolored hair", "two-tone hair", "streaked hair",
                                            "gradient hair"))
    hair = ""
    if colors or shapes:
        main = colors[0] if colors else ""
        hair = " ".join(x for x in (", ".join(shapes[:2]), main) if x).strip() + " hair"
        if two_tone and len(colors) > 1:
            hair += f" with {colors[1]} tips"
        elif len(colors) > 1:
            hair += f" with {colors[1]} highlights"
    else:
        # Wörter direkt vor "hair" ("a man with curly black hair" -> "curly black hair"), Füllwörter weg
        m = re.search(r"((?:[a-z-]+ ){0,4})hair\b(?: with ((?:[a-z-]+ ?){1,3}?)(?= and |,|$| smiling| wearing))?", first)
        if m:
            words = [w for w in m.group(1).split() if w not in _STOP]
            if words:
                hair = " ".join(words) + " hair" + (f" with {m.group(2).strip()}" if m.group(2) else "")
    out["hair"] = re.sub(r"\s+", " ", hair).replace("blond hair", "blonde hair")
    others = [x for x in hair_tags if not x.endswith(" hair")]
    # Mimik und Merkmale aus dem Satz übernehmen (sonst lächelt z. B. niemand mehr)
    for word, cue in (("smil", "smiling"), ("grin", "big smile"), ("braces", "dental braces"),
                      ("freckle", "freckles"), ("beard", "beard"), ("mustache", "mustache"),
                      ("moustache", "mustache"), ("earring", "earring")):
        if word in text and cue not in others:
            others.append(cue)
    out["look"] = ", ".join(dict.fromkeys(others))[:120]
    return out


def analyze(img: Image.Image, path=None, export=None, fallback: FaceOptions | None = None,
            describe=None) -> Analysis:
    """describe(img) -> (caption, tags) – Bildbeschreibung über Forge (darf fehlen oder fehlschlagen)."""
    fb = fallback or FaceOptions()
    a = Analysis(country=fb.country, src={"age": SRC_GUESS, "gender": SRC_GUESS, "country": SRC_SETTINGS})
    caption, tags = "", ""
    if describe is not None:
        try:
            caption, tags = describe(img)
        except Exception:  # noqa: BLE001 – ohne Beschreibung geht es auch
            caption, tags = "", ""
    a.caption = caption
    parsed = parse_caption(caption, tags)
    if parsed.get("gender"):
        a.gender, a.src["gender"] = parsed["gender"], SRC_IMAGE
    if parsed.get("age"):
        a.age, a.src["age"] = parsed["age"], SRC_GUESS
    a.hair = parsed.get("hair", "")
    measured = hair_color(img)  # Farbe direkt aus dem Bild – Bildbeschreibungen nennen sie oft nicht
    if measured and not any(c in a.hair for c in _HAIR_COLORS):
        style = a.hair.replace(" hair", "").split(" with ")[0].strip() if a.hair else ""
        tips = measured.split(" hair", 1)[1]
        a.hair = " ".join(x for x in (style, measured.split(" hair")[0]) if x) + " hair" + tips
    if a.hair:
        a.src["hair"] = SRC_IMAGE
    look = [x for x in (skin_tone(img), parsed.get("look", "")) if x]
    a.look = ", ".join(look)

    p = export.find(path=path) if (export is not None and path is not None) else None
    if p is not None:
        if p.age:
            a.age, a.src["age"] = int(p.age), SRC_FM
        if p.country:
            a.country, a.src["country"] = p.country, SRC_FM
        a.country2 = p.country2 if p.country2 and p.country2 != a.country else NO_SECOND
        if p.personality:
            a.personality, a.src["personality"] = p.personality, SRC_FM
    return a


def options_for(a: Analysis, base: FaceOptions | None = None) -> FaceOptions:
    """Beschreibung für die Alterung eines fremden Bildes."""
    o = copy.deepcopy(base or FaceOptions())
    o.country = a.country or o.country
    o.second_country = a.country2 or NO_SECOND
    o.ethnicity = AUTO
    o.gender = a.gender
    o.age_min = o.age_max = int(a.age)
    o.hair_color = o.hair_style = o.facial_hair = AUTO
    o.hair_text = a.hair
    o.look_text = a.look
    if a.personality:
        o.personality = a.personality
    o.extra_prompt = ""
    return o


def new_seed() -> int:
    return random.randint(1, 2**31 - 1)
