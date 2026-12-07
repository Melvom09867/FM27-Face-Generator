"""v1.8.8.2: Bart-Altersgrenzen, eigene Einstellungen mit Vorrang, Strähnchen-Farbe, IS-Net ohne Altregeln."""
import json

from fm27facegen import prompts, settings
from fm27facegen.prompts import FaceOptions, beard_for_age, build_prompt

CHOSEN = dict(hair_color="Blond", hair_dye="Strähnchen", dye_color="Pink", hair_style="Lang glatt",
              facial_hair="Sehr langer Vollbart", skin_tone="Sehr dunkel", eye_color="Blau",
              country="Deutschland", ethnicity="Osteuropäisch / Slawisch")


def test_beard_age_steps():
    steps = {a: beard_for_age("Sehr langer Vollbart", a) for a in (15, 16, 17, 18, 20, 23)}
    assert steps == {15: "Leichter Bartschatten", 16: "Dreitagebart", 17: "Kurzer Vollbart", 18: "Vollbart",
                     20: "Langer Vollbart", 23: "Sehr langer Vollbart"}
    assert beard_for_age("Schnurrbart", 15) == "Schnurrbart-Flaum"
    assert beard_for_age("Glattrasiert", 14) == "Glattrasiert"


def test_teen_never_gets_long_beard():
    p = build_prompt(FaceOptions(**CHOSEN), seed=1, age=15).prompt
    assert "bushy" not in p and "full beard" not in p


def test_own_settings_lead_and_override():
    fp = build_prompt(FaceOptions(**CHOSEN), seed=39707986, age=25)
    first = fp.prompt.split("youth footballer")[0].split("professional footballer")[0]
    for w in ("very dark deep brown skin", "pink highlights", "long straight hair", "very long thick bushy beard",
              "blue eyes"):
        assert w in first, w
    assert "Slavic" not in fp.prompt and "youthful face" not in fp.prompt
    for w in ("short hair", "clean-shaven", "pale skin"):
        assert w in fp.negative


def test_automatic_unchanged_negative():
    fp = build_prompt(FaceOptions(), seed=3)
    assert fp.negative == prompts.NEGATIVE_PROMPT


def test_highlight_color_and_migration(tmp_path):
    assert "blonde highlights" in build_prompt(FaceOptions(hair_dye="Strähnchen", dye_color="Blond"), seed=2).prompt
    p = tmp_path / "e.json"
    p.write_text(json.dumps({"version": 8, "face": {"hair_dye": "Strähnchen", "dye_color": "Rot"}}), encoding="utf-8")
    assert settings.load(p).face.dye_color == "Blond"


def test_isnet_skips_old_rules(monkeypatch):
    import numpy as np
    from PIL import Image
    from fm27facegen import imaging, segment
    mask = Image.new("L", (64, 64), 255)
    monkeypatch.setattr(segment, "person_mask", lambda img: mask)
    monkeypatch.setattr(segment, "mask_kind", lambda: "isnet")
    called = []
    monkeypatch.setattr(imaging, "_clean_alpha", lambda *a: called.append(1) or a[1])
    imaging.remove_background(Image.new("RGB", (64, 64), (20, 20, 20)), None)
    assert not called
