"""Erzeugt aus den Einstellungen einen Bild-Prompt (zufällig, aber reproduzierbar per Seed)."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from .data import COUNTRIES, ETHNICITIES
from .personality import NONE as NO_PERSONALITY, PERSONALITIES, RANDOM as RANDOM_PERSONALITY, STRENGTHS, personality_features

AUTO = "Automatisch"

# Auswahl in der Oberfläche (Deutsch) -> Prompt-Text (Englisch)
HAIR_COLORS = {
    AUTO: None,
    "Schwarz": "black",
    "Dunkelbraun": "dark brown",
    "Braun": "brown",
    "Hellbraun": "light brown",
    "Dunkelblond": "dark blonde",
    "Blond": "blonde",
    "Rotblond": "strawberry blonde",
    "Rot": "red copper",
    "Blondiert / gefärbt": "bleached platinum blonde dyed",   # bis 1.8.8 – jetzt unter "Färbung"
}
HIDDEN_OPTIONS = {"Blondiert / gefärbt"}   # nur noch für ältere Bilder/Einstellungen, nicht mehr in der Auswahl

# Färbung (neu in 1.8.8.1): getrennt von der Naturfarbe -> z. B. schwarzes Haar mit blondierter Oberseite
NO_DYE = "Keine"
HAIR_DYES = {
    NO_DYE: None,
    "Blondierte Oberseite": "two-tone hair, bleached blonde top with dark natural sides",
    "Platinblond": "bleached platinum blonde hair",
    "Blondierte Spitzen": "bleached blonde frosted tips",
    "Strähnchen": "{dye} highlights streaks",
    "Bunt gefärbte Spitzen": "{dye} dyed hair tips",
}
DYE_COLORS = {
    "Blond": "blonde",          # Standard für Strähnchen
    "Rot": "bright red",
    "Pink": "pink",
    "Blau": "electric blue",
    "Grün": "green",
    "Lila": "purple",
    "Orange": "orange",
    "Silber": "silver grey",
}

# Frisuren in Gruppen: Schlüssel mit "#" sind Zwischenüberschriften (nicht auswählbar)
HAIR_STYLES_MALE = {
    AUTO: None,
    "#kurz": None,
    "Kurz & ordentlich": "short neat haircut",
    "Buzzcut": "buzz cut",
    "Crew Cut": "crew cut",
    "French Crop": "textured french crop with a short fringe",
    "Seitenscheitel": "classic side part haircut",
    "#fade": None,
    "Fade": "skin fade haircut with short textured top",
    "Low Fade": "low fade haircut with textured top",
    "High Fade": "high skin fade haircut",
    "Undercut": "undercut with longer hair on top",
    "Slick Back": "slicked back hair with undercut",
    "Tolle / Quiff": "voluminous quiff with short sides",
    "Pompadour": "pompadour hairstyle with faded sides",
    "#mittel": None,
    "Mittellang / zerzaust": "messy medium-length hair",
    "Mittelscheitel": "curtain haircut with middle part",
    "Mullet": "modern mullet haircut",
    "#lang": None,
    "Schulterlang gewellt": "shoulder-length wavy hair with middle part",
    "Lang glatt": "long straight hair past the shoulders",
    "Lang mit Dutt": "long hair tied in a man bun",
    "#locken": None,
    "Locken": "short curly hair",
    "Afro": "short afro",
    "Afro-Irokese": "afro mohawk with shaved sides",
    "Twists / Dreads": "short twists",
    "#geflochten": None,
    "Cornrows / Braids": "cornrows",
    "Dreadlocks": "long dreadlocks",
    "Dreads zurückgebunden": "dreadlocks tied back",
    "Braids zurückgebunden": "long braids tied back",
    "#sonst": None,
    "Irokese": "mohawk with shaved sides",
    "Glatze / rasiert": "clean shaved head",
}

HAIR_STYLES_FEMALE = {
    AUTO: None,
    "Pferdeschwanz": "hair tied back in a ponytail",
    "Dutt": "hair in a tight bun",
    "Kurz / Pixie": "short pixie cut",
    "Schulterlang": "shoulder-length hair tucked behind the ears",
    "Lang offen": "long loose hair",
    "Geflochten": "braided hair",
    "Locken zurückgebunden": "curly hair tied back",
    "Afro-Puff": "afro puff",
    "Box Braids": "box braids tied back",
    "Cornrows": "cornrows",
    "Kurz rasiert": "very short buzz cut",
}

FACIAL_HAIR = {
    AUTO: None,
    "Glattrasiert": "clean-shaven",
    "Schnurrbart-Flaum": "faint teenage moustache fuzz",
    "Leichter Bartschatten": "light stubble",
    "Dreitagebart": "short stubble beard",
    "Schnurrbart": "thick moustache",
    "Ziegenbart": "goatee",
    "Kinnbart": "chin beard",
    "Koteletten": "long sideburns",
    "Kurzer Vollbart": "short trimmed full beard",
    "Vollbart": "thick full beard",
    "Langer Vollbart": "long full beard",
    "Sehr langer Vollbart": "very long thick bushy beard",
}
# Ausdrücklich gewählte (deutliche) Bärte werden betont – sonst lässt das Modell sie bei Jugendlichen weg
_STRONG_BEARDS = {"Schnurrbart", "Ziegenbart", "Kinnbart", "Koteletten", "Kurzer Vollbart", "Vollbart",
                  "Langer Vollbart", "Sehr langer Vollbart"}

# Ab welchem Alter ein GEWÄHLTER Bart gemalt wird – jüngere bekommen die stärkste erlaubte Vorstufe
BEARD_MIN_AGE = {
    "Dreitagebart": 16, "Schnurrbart": 16, "Koteletten": 16,
    "Ziegenbart": 17, "Kinnbart": 17, "Kurzer Vollbart": 17,
    "Vollbart": 18, "Langer Vollbart": 20, "Sehr langer Vollbart": 23,
}
_BEARD_FALLBACK = {
    "Sehr langer Vollbart": "Langer Vollbart", "Langer Vollbart": "Vollbart", "Vollbart": "Kurzer Vollbart",
    "Kurzer Vollbart": "Dreitagebart", "Ziegenbart": "Dreitagebart", "Kinnbart": "Dreitagebart",
    "Dreitagebart": "Leichter Bartschatten", "Koteletten": "Leichter Bartschatten",
    "Schnurrbart": "Schnurrbart-Flaum",
}


def beard_for_age(key: str, age: int) -> str:
    """Gewählter Bart -> der Bart, der in diesem Alter gemalt wird (z. B. 'Sehr langer Vollbart' mit 16 ->
    'Dreitagebart')."""
    while key in BEARD_MIN_AGE and age < BEARD_MIN_AGE[key]:
        key = _BEARD_FALLBACK[key]
    return key


_DARK_SKINS = {"Hellbraun", "Braun", "Dunkelbraun", "Sehr dunkel"}
_LIGHT_SKINS = {"Sehr hell", "Hell"}
_LONG_STYLE_WORDS = ("long", "shoulder", "past the", "ponytail", "man bun", "dreadlocks")
_SHORT_STYLE_WORDS = ("buzz", "shaved", "bald", "crew cut", "crop", "skin fade")

SKIN_TONES = {
    AUTO: None,
    "Sehr hell": "very fair pale skin",
    "Hell": "fair light skin",
    "Hell-oliv": "light olive skin",
    "Oliv": "olive skin",
    "Hellbraun": "light brown skin",
    "Braun": "brown skin",
    "Dunkelbraun": "dark brown skin",
    "Sehr dunkel": "very dark deep brown skin",
}

EYE_COLORS = {
    AUTO: None,
    "Dunkelbraun": "dark brown eyes",
    "Braun": "brown eyes",
    "Haselnuss": "hazel eyes",
    "Grün": "green eyes",
    "Blau": "blue eyes",
    "Grau": "grey eyes",
}


def selectable(options: dict) -> list[str]:
    """Schlüssel für die Auswahl (ohne versteckte Altwerte)."""
    return [k for k in options if k not in HIDDEN_OPTIONS]


def is_header(key: str) -> bool:
    return key.startswith("#")


EXPRESSIONS = {
    "Neutral (Passfoto)": "neutral serious expression",
    "Leichtes Lächeln": "slight closed-mouth smile",
    "Lächeln": "friendly smile",
    "Gemischt (zufällig)": None,
}

CLOTHING = {
    "Schlichtes T-Shirt": "a plain {color} crew-neck t-shirt",
    "Trainingsshirt": "a plain {color} sports training top",
    "Trikot ohne Logo": "a plain {color} football jersey without logos or text",
    "Polo-Shirt": "a plain {color} polo shirt",
}

# Trikot-Muster: Schlüssel -> Art (None = einfarbig, Beschreibung wie bisher)
SHIRT_PATTERNS = {
    "Einfarbig": None,
    "Längsstreifen": "stripes",
    "Querstreifen": "hoops",
    "Andersfarbige Ärmel": "sleeves",
    "Andersfarbiger Kragen": "collar",
}
_GARMENT_NOUNS = {
    "Schlichtes T-Shirt": "crew-neck t-shirt",
    "Trainingsshirt": "sports training top",
    "Trikot ohne Logo": "football jersey",
    "Polo-Shirt": "polo shirt",
}

SHIRT_COLORS = {
    "Zufällig": None,
    "Weiß": "white",
    "Schwarz": "black",
    "Grau": "grey",
    "Dunkelblau": "navy blue",
    "Hellblau": "light blue",
    "Rot": "red",
    "Grün": "green",
    "Gelb": "yellow",
    "Orange": "orange",
    "Lila": "purple",
    "Bordeaux": "maroon",
}

BACKGROUNDS = {
    "Transparent (FM-Cut-out)": "plain uniform light grey background",
    "Hellgrau (Studio)": "plain uniform light grey studio background",
    "Weiß": "plain uniform white studio background",
    "Dunkelgrau": "plain uniform dark grey studio background",
}
TRANSPARENT_BG = "Transparent (FM-Cut-out)"

GENDERS = {"Männlich": "male", "Weiblich": "female"}

NO_SECOND = "—"
PARENT_MODES = {
    "Beide Eltern aus diesem Land": "both",
    "Ein Elternteil (gemischt)": "one",
    "Zufällig": "random",
}

NEGATIVE_PROMPT = (
    "cartoon, anime, illustration, painting, drawing, 3d render, cgi, doll, plastic skin, "
    "airbrushed, beauty filter, makeup, deformed, distorted face, asymmetrical eyes, extra limbs, "
    "hands, blurry, out of focus, low quality, jpeg artifacts, text, watermark, logo, brand logo, crest, badge, "
    "emblem, sponsor, signature, "
    "frame, border, sunglasses, glasses, hat, cap, headphones, multiple people, cropped head, "
    "tilted head, profile view, busy background"
)

_STYLE_POOLS_MALE = {
    "straight": ["short neat side-parted haircut", "short textured crop", "buzz cut",
                 "skin fade haircut with short textured top", "messy medium-length hair",
                 "curtain haircut with middle part", "undercut with slicked back top", "short spiky hair"],
    "wavy": ["short wavy hair", "messy medium-length wavy hair", "curtain haircut with middle part",
             "skin fade haircut with wavy top", "short textured crop", "buzz cut"],
    "curly": ["short curly hair", "curly top with low fade", "medium-length curly hair", "buzz cut",
              "tight curls with taper fade"],
    "coily": ["short afro", "high-top fade", "buzz cut", "short twists", "cornrows",
              "low cut with waves", "short dreadlocks", "taper fade with short coily top"],
}
_STYLE_POOLS_FEMALE = {
    "straight": ["hair tied back in a ponytail", "hair in a tight bun", "shoulder-length hair tucked behind the ears",
                 "short pixie cut", "french braid", "short bob haircut"],
    "wavy": ["wavy hair tied back in a ponytail", "messy bun", "shoulder-length wavy hair", "french braid"],
    "curly": ["curly hair tied back in a ponytail", "curly bun", "shoulder-length curly hair"],
    "coily": ["box braids tied back", "afro puff", "cornrows", "short natural afro", "braided bun"],
}

_SKIN_TEEN = ["a few mild acne spots", "slightly oily teenage skin", "a small blemish on the chin"]
_SKIN_ANY = ["a small mole on the cheek", "slight under-eye shadows", "faint scar on the eyebrow"]


@dataclass
class FaceOptions:
    country: str = "Deutschland"
    ethnicity: str = AUTO           # AUTO oder Schlüssel aus ETHNICITIES
    second_country: str = NO_SECOND  # Herkunft der Eltern (optional)
    parent_mode: str = "Zufällig"
    gender: str = "Männlich"
    age_min: int = 15
    age_max: int = 17
    hair_color: str = AUTO
    hair_dye: str = NO_DYE
    dye_color: str = "Rot"
    hair_style: str = AUTO
    facial_hair: str = AUTO
    skin_tone: str = AUTO
    eye_color: str = AUTO
    expression: str = "Neutral (Passfoto)"
    clothing: str = "Trainingsshirt"
    shirt_color: str = "Zufällig"
    shirt_color2: str = "Zufällig"   # Zweitfarbe (nur bei Mustern)
    shirt_pattern: str = "Einfarbig"
    background: str = TRANSPARENT_BG
    skin_details: bool = True
    extra_prompt: str = ""
    personality: str = NO_PERSONALITY
    personality_strength: str = "Normal"
    tattoo_min_age: int = 16
    # Fremde Bilder: aus dem Bild erkannte Haare/Merkmale (ersetzt die gewürfelten Haare)
    hair_text: str = ""
    look_text: str = ""
    force_tattoo: bool = False     # immer ein Tattoo (ab tattoo_min_age), unabhängig von der Persönlichkeit


@dataclass
class FacePrompt:
    prompt: str
    negative: str
    seed: int
    meta: dict = field(default_factory=dict)


# Hinweis zur Reproduzierbarkeit: Jeder Zufallswert wird IMMER gezogen (auch wenn er nicht
# gebraucht wird) und nur über rng.random() – so liefert derselbe Seed bei einem anderen Alter
# exakt dieselben übrigen Merkmale. Das ist die Grundlage für die Alterungs-Sets.

def _weighted(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights)
    total = float(sum(weights.values())) or 1.0
    x = rng.random() * total
    for k in keys:
        x -= weights[k]
        if x < 0:
            return k
    return keys[-1]


def _pick(rng: random.Random, items: list[str]) -> str:
    return items[min(int(rng.random() * len(items)), len(items) - 1)]


def _merge(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
    ta, tb = sum(a.values()) or 1, sum(b.values()) or 1
    out: dict[str, float] = {}
    for d, t in ((a, ta), (b, tb)):
        for k, v in d.items():
            out[k] = out.get(k, 0) + v / t
    return out


def ethnicity_label(key: str) -> str:
    return ETHNICITIES[key]["label"] if key in ETHNICITIES else key


def ethnicity_key_from_label(label: str) -> str:
    if label == AUTO:
        return AUTO
    for key, eth in ETHNICITIES.items():
        if eth["label"] == label:
            return key
    return label if label in ETHNICITIES else AUTO


def _dominant(mix: dict[str, float]) -> str:
    pure = {k: v for k, v in mix.items() if k != "MIXED"} or mix
    return max(pure, key=pure.get)


def _heritage(key: str) -> str:
    return ETHNICITIES[key]["prompt"].split(",")[0]


def _age_phrase(age: int, gender: str) -> str:
    if gender == "female":
        noun = "teenage girl" if age <= 17 else ("young woman" if age <= 23 else "woman")
    else:
        noun = "teenage boy" if age <= 17 else ("young man" if age <= 23 else "man")
    return f"{age}-year-old {noun}"


# Tattoos in Stufen – nach Ausprägung der Persönlichkeit (Dezent/Normal/Deutlich). Kleine Tattoos an einer
# Stelle verschwinden oft hinter dem Kragen oder werden vom Modell weggelassen, deshalb ab "Normal" großflächig am
# Hals. Stelle und Gesichts-Tattoo hängen nur am Seed (eigener Zufall): beim Altern bleibt alles gleich.
TATTOO_SPOTS = [
    ("visible dark ink tattoo on the front side of the neck just above the collar", 4),
    ("visible dark ink tattoo on the neck right below the ear", 3),
    ("small visible tattoo behind the ear running down the neck", 2),
    ("small visible tattoo next to the eye on the temple", 1),
]
TATTOO_WEIGHT = 1.35
TATTOO_LEVELS = {
    1: ("{spot}", 1.35),
    2: ("several black ink tattoos on the neck clearly visible above the collar", 1.4),
    3: ("heavily tattooed neck covered in large black ink tattoos above the collar", 1.5),
}
FACE_TATTOO = ("small black ink face tattoos on the temple and below the eye", 1.35)
FACE_TATTOO_CHANCE = {1: 0.0, 2: 0.06, 3: 0.15}  # selten auch zufällig
FACE_TATTOO_CHANCE_FORCED = 0.2


def tattoo_spot(seed: int) -> str:
    r = random.Random(seed * 7919 + 17).random() * sum(w for _, w in TATTOO_SPOTS)
    for text, w in TATTOO_SPOTS:
        r -= w
        if r <= 0:
            return text
    return TATTOO_SPOTS[0][0]


def _is_ink(cue: str) -> bool:
    """Persönlichkeits-Merkmal wünscht ein Tattoo ("no tattoos …" zählt nicht)."""
    c = cue.lower().lstrip("( ")
    return "tattoo" in c and not c.startswith(("no ", "without "))


def tattoo_text(seed: int, level: int, forced: bool = False) -> str:
    """Fertiger (gewichteter) Prompt-Teil für ein Tattoo der Stufe 1–3, ggf. mit seltenem Gesichts-Tattoo."""
    level = max(1, min(3, int(level)))
    text, weight = TATTOO_LEVELS[level]
    out = f"({text.format(spot=tattoo_spot(seed))}:{weight})"
    chance = max(FACE_TATTOO_CHANCE[level], FACE_TATTOO_CHANCE_FORCED if forced else 0.0)
    if random.Random(seed * 104729 + 3).random() < chance:
        out += f", ({FACE_TATTOO[0]}:{FACE_TATTOO[1]})"
    return out


def _age_features(age: int, gender: str) -> list[str]:
    who = "woman" if gender == "female" else "man"
    if age <= 17:
        return ["youthful face"]
    if age <= 21:
        return []
    if age <= 24:
        return ["young adult face, more defined jawline"]
    if age <= 29:
        return [f"(adult face of a {who} in the late twenties:1.15)",
                "defined mature jawline and cheekbones", "no baby fat"]
    if age <= 33:
        return [f"(mature face of a {who} in the early thirties:1.25)", "fine lines around the eyes",
                "faint forehead lines", "slightly weathered skin"]
    if age <= 37:
        return [f"(mature face of a {who} in the mid thirties:1.3)", "visible crow's feet", "forehead lines",
                "first grey hairs at the temples" if gender == "male" else "fine wrinkles"]
    return [f"(weathered face of a {who} approaching forty:1.3)", "forehead wrinkles", "deep crow's feet",
            "greying hair at the temples"]


def _facial_hair_pool(age: int) -> dict[str, int]:
    if age <= 15:
        return {"clean-shaven, smooth youthful face": 85, "faint teenage moustache fuzz": 15}
    if age <= 17:
        return {"clean-shaven": 60, "faint teenage moustache fuzz": 25, "very light patchy stubble": 15}
    if age <= 21:
        return {"clean-shaven": 45, "light stubble": 35, "short stubble beard": 15, "thin moustache": 5}
    return {"clean-shaven": 30, "light stubble": 30, "short stubble beard": 25, "short trimmed full beard": 15}


_GENERIC = {"texture": {"straight": 40, "wavy": 30, "curly": 15, "coily": 15},
            "hair": {"black": 45, "dark brown": 35, "brown": 15, "light brown": 5}, "freckles": 0.02}


def build_prompt(opts: FaceOptions, seed: int | None = None, age: int | None = None) -> FacePrompt:
    """Erzeugt einen Prompt. Gleiche Optionen + gleicher Seed = gleiche Person.

    ``age`` überschreibt das Alter, alle anderen Merkmale bleiben gleich (Alterungs-Set).
    """
    if seed is None:
        seed = random.randint(1, 2**31 - 1)
    rng = random.Random(seed)
    gender = GENDERS.get(opts.gender, "male")

    # --- Herkunft -----------------------------------------------------------------------
    known = opts.country in COUNTRIES
    country_en, mix1 = COUNTRIES.get(opts.country, (opts.country, {"EUR_W": 1}))
    second = opts.second_country if opts.second_country in COUNTRIES and opts.second_country != opts.country else None
    mix2 = COUNTRIES[second][1] if second else mix1
    draw1, draw2 = _weighted(rng, mix1), _weighted(rng, mix2)
    mode = PARENT_MODES.get(opts.parent_mode, "random")
    coin = rng.random()
    if mode == "random":
        mode = "both" if coin < 0.5 else "one"

    role = "youth footballer" if (age if age is not None else opts.age_max) <= 21 else "professional footballer"
    origin = f"{role} from {country_en}"
    if opts.ethnicity in ETHNICITIES:
        eth_keys = [opts.ethnicity]
    elif second and mode == "both":
        eth_keys = [draw2]
    elif second:
        # ein Elternteil aus dem Geburtsland (dort übliche Herkunft), einer aus dem zweiten Land
        p1, p2 = _dominant(mix1), (draw2 if draw2 != "MIXED" else _dominant(mix2))
        eth_keys = [p1] if p1 == p2 else [p1, p2]
    elif known:
        eth_keys = [draw1]
    else:
        eth_keys = []  # unbekanntes Land: die KI entscheidet anhand des Ländernamens
    if second:
        roots = second if mode == "both" else f"{opts.country} and {second}"
        roots_en = COUNTRIES[second][0] if mode == "both" else f"{country_en} and {COUNTRIES[second][0]}"
        origin += f", family roots in {roots_en}"
    else:
        roots = opts.country

    if len(eth_keys) == 2:
        e1, e2 = (ETHNICITIES[k] for k in eth_keys)
        eth_text = f"mixed-heritage, half {_heritage(eth_keys[0])} and half {_heritage(eth_keys[1])}"
        texture_w, hair_w = _merge(e1["texture"], e2["texture"]), _merge(e1["hair"], e2["hair"])
        freckles = (e1["freckles"] + e2["freckles"]) / 2
        eth_label = f"{e1['label']} + {e2['label']}"
    elif eth_keys:
        e = ETHNICITIES[eth_keys[0]]
        eth_text, texture_w, hair_w, freckles, eth_label = e["prompt"], e["texture"], e["hair"], e["freckles"], e["label"]
    else:
        eth_text, texture_w, hair_w, freckles, eth_label = "", _GENERIC["texture"], _GENERIC["hair"], 0.02, "durch KI"

    # --- Alter -------------------------------------------------------------------------
    lo, hi = sorted((int(opts.age_min), int(opts.age_max)))
    drawn_age = lo + min(int(rng.random() * (hi - lo + 1)), hi - lo)
    age = int(age) if age is not None else drawn_age

    # --- Haare -------------------------------------------------------------------------
    texture = _weighted(rng, texture_w)
    drawn_color = _weighted(rng, hair_w)
    hair_color = HAIR_COLORS.get(opts.hair_color) or drawn_color
    pools = _STYLE_POOLS_FEMALE if gender == "female" else _STYLE_POOLS_MALE
    drawn_style = _pick(rng, pools[texture])
    style_map = HAIR_STYLES_FEMALE if gender == "female" else HAIR_STYLES_MALE
    hair_style = style_map.get(opts.hair_style) or drawn_style
    dye = HAIR_DYES.get(opts.hair_dye)
    if dye:
        dye = dye.format(dye=DYE_COLORS.get(opts.dye_color, "bright red"))
        if opts.hair_dye == "Platinblond":
            hair = f"({dye}:1.3), {hair_style}"
        else:
            hair = f"{hair_color} hair, ({dye}:1.3), {hair_style}"
    else:
        hair = f"{hair_color} hair, {hair_style}"
    hair_chosen = bool(dye) or opts.hair_color in HAIR_COLORS and HAIR_COLORS[opts.hair_color] is not None or \
        bool(style_map.get(opts.hair_style))
    if opts.hair_style in style_map and style_map[opts.hair_style] and opts.hair_style not in ("Kurz & ordentlich",):
        # ausdrücklich gewählte Frisur betonen (seltene Frisuren setzt das Modell sonst ungenau um)
        hair = hair.replace(hair_style, f"({hair_style}:1.25)")
    if opts.hair_text.strip():
        hair = opts.hair_text.strip()
        hair_chosen = False
    # Eigene Einstellungen haben Vorrang: sie stehen vorne im Prompt, Widersprechendes fliegt raus und das
    # Gegenteil kommt ins Negativ-Prompt (bei Lightning/CFG 1,5 wirkt Gewichtung allein zu schwach).
    lead: list[str] = []
    negs: list[str] = []
    if hair_chosen:
        lead.append(hair)
        low = hair_style.lower()
        if style_map.get(opts.hair_style) and any(w in low for w in _LONG_STYLE_WORDS):
            negs.append("short hair, buzz cut")
        elif style_map.get(opts.hair_style) and any(w in low for w in _SHORT_STYLE_WORDS):
            negs.append("long hair")
        if opts.hair_dye in (NO_DYE, "") and HAIR_COLORS.get(opts.hair_color):
            if "blonde" in hair_color or "red" in hair_color:
                negs.append("black hair, dark brown hair")
            elif hair_color in ("black", "dark brown"):
                negs.append("blonde hair")

    # --- Gesicht -----------------------------------------------------------------------
    parts_face: list[str] = list(_age_features(age, gender))
    if opts.look_text.strip():
        parts_face.insert(0, opts.look_text.strip())
    fh_roll = rng.random()
    beard_chosen = False
    if gender == "male":
        beard_key = beard_for_age(opts.facial_hair, age) if opts.facial_hair in FACIAL_HAIR else opts.facial_hair
        fixed = FACIAL_HAIR.get(beard_key)
        if fixed:
            # gewählt = wird umgesetzt, ab dem passenden Alter (jüngere: Vorstufe); "Automatisch" altersgerecht
            beard_chosen = True
            if beard_key in _STRONG_BEARDS or beard_key == "Dreitagebart":
                lead.append(f"({fixed}:1.35)")
                parts_face = [p for p in parts_face if p != "youthful face"]
                negs.append("clean-shaven, beardless face")
            elif beard_key == "Glattrasiert":
                lead.append(fixed)
                negs.append("beard, stubble, moustache")
            else:
                parts_face.append(fixed)
        else:
            pool = _facial_hair_pool(age)
            total = sum(pool.values())
            x = fh_roll * total
            for k, w in pool.items():
                x -= w
                if x < 0:
                    parts_face.append(k)
                    break

    r_freckle, r_teen, r_teen_pick, r_any, r_any_pick = (rng.random() for _ in range(5))
    if opts.skin_details:
        if r_freckle < freckles:
            parts_face.append("light freckles")
        if age <= 18 and r_teen < 0.3:
            parts_face.append(_SKIN_TEEN[min(int(r_teen_pick * len(_SKIN_TEEN)), len(_SKIN_TEEN) - 1)])
        if r_any < 0.15:
            parts_face.append(_SKIN_ANY[min(int(r_any_pick * len(_SKIN_ANY)), len(_SKIN_ANY) - 1)])

    expr_pool = [v for v in EXPRESSIONS.values() if v]
    drawn_expr = _pick(rng, expr_pool)
    expression = EXPRESSIONS.get(opts.expression) or drawn_expr

    color_pool = [v for v in SHIRT_COLORS.values() if v]
    drawn_color_shirt = _pick(rng, color_pool)
    color = SHIRT_COLORS.get(opts.shirt_color) or drawn_color_shirt
    clothing = CLOTHING.get(opts.clothing, CLOTHING["Schlichtes T-Shirt"]).format(color=color)

    # --- Persönlichkeit (immer gleiche Anzahl Zufallszahlen ziehen -> Alterungs-Sets bleiben stabil)
    r_pers = rng.random()
    pers_randoms = [rng.random() for _ in range(8)]
    personality = opts.personality
    if personality == RANDOM_PERSONALITY:
        names = list(PERSONALITIES)
        personality = names[min(int(r_pers * len(names)), len(names) - 1)]
    pers_expr, pers_cues = personality_features(
        personality, gender, age, int(opts.tattoo_min_age), STRENGTHS.get(opts.personality_strength, 2), pers_randoms)
    if opts.hair_text.strip():
        # fremdes Bild: Frisur und Ausdruck kommen aus dem Bild – Persönlichkeit nur als Stil, ohne Haar/Mimik
        pers_expr = ""
        pers_cues = [c for c in pers_cues if "hair" not in c and "expression" not in c and "gaze" not in c]
    if pers_expr:
        expression = pers_expr
    if hair_chosen:   # eigene Frisur/Farbe schlägt Haar-Hinweise der Persönlichkeit
        pers_cues = [c for c in pers_cues if "hair" not in c]
    if beard_chosen:
        pers_cues = [c for c in pers_cues if not any(w in c for w in ("beard", "stubble", "moustache", "shaven"))]
    # Tattoo: aus der Persönlichkeit gezogen oder erzwungen -> sichtbare Stelle, betont und weit vorne,
    # sonst malt das Modell es kaum (Lightning, CFG 1,5). Keine neue Zufallszahl aus rng (Reproduzierbarkeit).
    # Achtung: gepflegte Persönlichkeiten (z. B. Musterprofi) haben "no tattoos, no jewellery" – das ist KEIN
    # Tattoo-Wunsch (1.8.7.9-Fehler: jeder bekam ein Tattoo).
    tattoo = ""
    wants = any(_is_ink(c) for c in pers_cues) or (opts.force_tattoo and age >= int(opts.tattoo_min_age))
    pers_cues = [c for c in pers_cues if not _is_ink(c)]
    if wants and age >= int(opts.tattoo_min_age):
        level = STRENGTHS.get(opts.personality_strength, 2)
        if opts.force_tattoo:
            level = max(level, 2)
        tattoo = tattoo_text(seed, level, forced=opts.force_tattoo)
        pers_cues = [c for c in pers_cues if "no tattoo" not in c]  # erzwungen schlägt "no tattoos"
    background = BACKGROUNDS.get(opts.background, BACKGROUNDS["Hellgrau (Studio)"])

    # --- Trikot-Muster mit Zweitfarbe. Neue Zufallszahl erst NACH allen bisherigen ziehen und einfarbig
    # exakt wie bisher beschreiben -> ältere Bilder bleiben beim Alterungs-Set reproduzierbar.
    r_color2 = rng.random()
    pattern = SHIRT_PATTERNS.get(opts.shirt_pattern)
    if pattern:
        others = [c for c in color_pool if c != color]
        color2 = SHIRT_COLORS.get(opts.shirt_color2) or others[min(int(r_color2 * len(others)), len(others) - 1)]
        noun = _GARMENT_NOUNS.get(opts.clothing, _GARMENT_NOUNS["Schlichtes T-Shirt"])
        clothing = {
            "stripes": f"a {color} and {color2} vertically striped {noun}",
            "hoops": f"a {color} and {color2} horizontally hooped {noun}",
            "sleeves": f"a {color} {noun} with contrasting {color2} sleeves",
            "collar": f"a {color} {noun} with a contrasting {color2} collar",
        }[pattern]
        if opts.clothing == "Trikot ohne Logo":
            clothing += ", no logos or text"

    skin = SKIN_TONES.get(opts.skin_tone)
    if skin:
        # feste Hautfarbe gewinnt ganz: die Herkunft (Ethnie samt Hautangabe) fällt aus dem Prompt
        eth_text = ""
        lead.insert(0, f"({skin}:1.35)")
        if opts.skin_tone in _DARK_SKINS:
            negs.append("pale skin, fair skin, light skin, white skin")
        elif opts.skin_tone in _LIGHT_SKINS:
            negs.append("dark skin, brown skin, tanned skin")
    eyes = EYE_COLORS.get(opts.eye_color)
    if eyes:
        lead.append(f"({eyes}:1.25)")
    who = ", ".join(x for x in (_age_phrase(age, gender), *lead, eth_text, origin) if x)
    # Kurz halten: Bild-KIs gewichten den Anfang stärker, lange Prompts "verwässern" Details
    segments = [
        "football club media day headshot photo of a " + who,
        tattoo,
        *pers_cues,
        "" if hair_chosen else hair,
        *parts_face,
        expression,
        "facing the camera, centered, entire head and hair visible with empty space above the head, "
        "neck and shirt collar visible",
        # Mehr Schultern im Bild -> erfundene Logos/Wappen der KI fallen auf: ausdrücklich ohne
        f"wearing {clothing}, plain fabric without any logos, crests or lettering",
        background,
        "bright soft even lighting, sharp focus, natural skin texture, realistic photo",
    ]
    if opts.extra_prompt.strip():
        segments.append(opts.extra_prompt.strip())

    prompt = ", ".join(s for s in segments if s)
    meta = {
        "seed": seed,
        "land": opts.country,
        "herkunft": roots,
        "ethnie": eth_label,
        "ethnie_key": "+".join(eth_keys) or "KI",
        "geschlecht": opts.gender,
        "alter": age,
        "haare": hair,
        "persoenlichkeit": personality if personality in PERSONALITIES else "",
        "tattoo": re.sub(r"\(([^():]+):[0-9.]+\)", r"\1", tattoo) if tattoo else "",
    }
    negative = ", ".join([NEGATIVE_PROMPT, *negs]) if negs else NEGATIVE_PROMPT
    return FacePrompt(prompt=prompt, negative=negative, seed=seed, meta=meta)


# ---------------------------------------------------------------------------
# Alter in einer bereits vorhandenen Beschreibung austauschen (für Bilder, zu denen nur die
# Beschreibung aus generiert.csv bekannt ist – z. B. aus älteren Programmversionen)
# ---------------------------------------------------------------------------
_AGE_RE = re.compile(r"\b(\d{1,2})-year-old (teenage boy|young man|man|teenage girl|young woman|woman)\b")
_ROLE_RE = re.compile(r"\b(youth academy football player|professional football player|youth footballer|"
                      r"professional footballer)\b")
_ALL_AGE_FEATURES = {f for a in range(14, 46) for g in ("male", "female") for f in _age_features(a, g)}
_YOUNG_FACIAL_HAIR = ("clean-shaven, smooth youthful face", "faint teenage moustache fuzz", "very light patchy stubble")


def reage_prompt(prompt: str, age: int, gender_key: str = "Männlich") -> str:
    """Ersetzt Altersangabe und altersabhängige Merkmale in einer fertigen Beschreibung."""
    gender = GENDERS.get(gender_key, "male")
    text = _AGE_RE.sub(_age_phrase(age, gender), prompt, count=1)
    role = "youth footballer" if age <= 21 else "professional footballer"
    text = _ROLE_RE.sub(role, text, count=1)
    parts = [p for p in text.split(", ") if p not in _ALL_AGE_FEATURES]
    if age >= 20:  # Teenager-Flaum passt nicht mehr
        parts = ["clean-shaven" if p in _YOUNG_FACIAL_HAIR else p for p in parts]
    insert_at = next((i + 1 for i, p in enumerate(parts) if "footballer" in p or "football player" in p), 1)
    return ", ".join(parts[:insert_at] + _age_features(age, gender) + parts[insert_at:])
