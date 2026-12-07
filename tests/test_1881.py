"""v1.8.8.1: neue Aussehen-Optionen, Gruppen-Überschriften, Migration v8, IS-Net."""
from fm27facegen import prompts, settings, segment
from fm27facegen.prompts import FaceOptions, build_prompt


def _prompt(**kw):
    f = FaceOptions(**kw)
    return build_prompt(f, seed=1234)


def _text(p):
    return p[0] if isinstance(p, tuple) else getattr(p, "positive", str(p))


def test_headers_not_selectable():
    heads = [k for k in prompts.HAIR_STYLES_MALE if prompts.is_header(k)]
    assert heads and all(prompts.HAIR_STYLES_MALE[k] is None for k in heads)
    # Überschrift als Wert -> keine Frisur erzwungen, Prompt bleibt gültig
    assert "None" not in _text(_prompt(hair_style=heads[0]))
    assert "Blondiert / gefärbt" not in prompts.selectable(prompts.HAIR_COLORS)
    assert "Dunkelblond" in prompts.selectable(prompts.HAIR_COLORS)


def test_dye_and_colors_in_prompt():
    t = _text(_prompt(hair_dye="Bunt gefärbte Spitzen", dye_color="Pink"))
    assert "pink" in t.lower()
    t = _text(_prompt(hair_dye="Platinblond"))
    assert "platinum" in t.lower()


def test_fixed_beard_for_teen_and_skin_eyes():
    t = _text(_prompt(facial_hair="Sehr langer Vollbart", age_min=25, age_max=26))
    assert "very long thick bushy beard" in t.lower()
    t = _text(_prompt(skin_tone=list(prompts.SKIN_TONES)[3], eye_color=list(prompts.EYE_COLORS)[2]))
    assert ":1.35)" in t and "eyes" in t.lower()


def test_same_seed_same_prompt():
    assert _text(_prompt()) == _text(_prompt())


def test_migration_v8_and_window(tmp_path):
    import json
    p = tmp_path / "e.json"
    p.write_text(json.dumps({"version": 7, "face": {"hair_color": "Blondiert / gefärbt"},
                             "window_maximized": False, "window_geometry": "1300x900+10+10"}), encoding="utf-8")
    s = settings.load(p)
    assert s.face.hair_color == prompts.AUTO and s.face.hair_dye == "Platinblond"
    assert s.window_maximized is False and s.window_geometry == "1300x900+10+10"
    assert settings.AppSettings().window_maximized is True


def test_isnet_model_constants():
    assert segment.MODEL_NAME == "isnet-general-use.onnx" and segment.MODEL_INPUT == 1024
