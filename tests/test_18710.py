"""1.8.7.10: Tattoos wieder nur über die Persönlichkeit (bzw. 'erzwingen'), nicht über 'no tattoos'."""
from fm27facegen.backends import BackendSettings, StableDiffusionWebUIBackend
from fm27facegen.personality import PERSONALITIES
from fm27facegen.prompts import FaceOptions, build_prompt

from test_1879 import Session

NO_INK = [name for name, d in PERSONALITIES.items()
          if any("no tattoo" in c[0] for c in d.get("cues", []))]


def test_groomed_personalities_never_get_tattoos():
    assert NO_INK, "Musterprofi & Co. haben 'no tattoos'"
    for name in NO_INK:
        for strength in ("Dezent", "Normal", "Deutlich"):
            o = FaceOptions(personality=name, personality_strength=strength, age_min=24, age_max=24)
            for seed in range(30):
                fp = build_prompt(o, seed=seed)
                assert fp.meta["tattoo"] == "", (name, strength, seed)
                assert "tattooed" not in fp.prompt and "ink tattoo" not in fp.prompt


def test_without_personality_no_tattoo_and_normal_cfg():
    sess = Session()
    be = StableDiffusionWebUIBackend(BackendSettings(), session=sess)
    for seed in range(20):
        fp = build_prompt(FaceOptions(age_min=22, age_max=22), seed=seed)
        assert fp.meta["tattoo"] == ""
        be.generate(fp)
        assert sess.calls[-1][1]["cfg_scale"] == 1.5 and sess.calls[-1][1]["steps"] == 6


def test_tattoo_still_follows_personality_chance_and_force():
    o = FaceOptions(personality="Unsportlich (Unsporting)", personality_strength="Deutlich", age_min=22, age_max=22)
    assert all(build_prompt(o, seed=s).meta["tattoo"] for s in range(10))
    o = FaceOptions(personality="Söldner (Mercenary)", personality_strength="Dezent", age_min=22, age_max=22)
    some = [bool(build_prompt(o, seed=s).meta["tattoo"]) for s in range(60)]
    assert 0 < sum(some) < 60                                     # % aus der Persönlichkeit
    pro = NO_INK[0]
    forced = build_prompt(FaceOptions(personality=pro, force_tattoo=True, age_min=22, age_max=22), seed=1)
    assert forced.meta["tattoo"] and "no tattoos" not in forced.prompt
