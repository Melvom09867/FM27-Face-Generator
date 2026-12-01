"""1.8.7.9: Altern neu gezeichnet (FaceID), Tattoo-Stufen, Spielerliste als ID.png, Einstellungen v6."""
import base64
import io
import json

from PIL import Image

from fm27facegen import settings as settings_mod
from fm27facegen.backends import TATTOO_CFG, BackendSettings, StableDiffusionWebUIBackend
from fm27facegen.generator import BACKUP_DIR, Generator, Job, aging_jobs, is_id_name, load_face
from fm27facegen.imaging import ProcessOptions
from fm27facegen.prompts import FaceOptions, build_prompt, tattoo_text

from test_core import fake_portrait


class Resp:
    def __init__(self, data):
        self._d, self.status_code, self.text = data, 200, ""

    def json(self):
        return self._d


class Session:
    def __init__(self, loras=()):
        self.calls = []
        self.loras = list(loras)

    def get(self, url, timeout=0):
        if "model_list" in url:
            return Resp({"model_list": ["ip-adapter-faceid-plusv2_sdxl"]})
        if "loras" in url:
            return Resp([{"name": n} for n in self.loras])
        return Resp({"sd_model_checkpoint": "RealVisXL_V5.0_Lightning"})

    def post(self, url, json=None, timeout=0):
        if json is not None:
            self.calls.append((url.rsplit("/", 1)[-1], json))
        buf = io.BytesIO()
        Image.new("RGB", (8, 8)).save(buf, "PNG")
        return Resp({"images": [base64.b64encode(buf.getvalue()).decode()]})


class Fake:
    """Lokales Backend: merkt sich, welcher Weg genommen wurde."""
    supports_img2img = True
    supports_faceid = True

    def __init__(self, faceid_ok=True):
        self.ok, self.used = faceid_ok, []
        self.last_settings = ""

    def generate(self, fp):
        self.used.append("txt2img")
        return fake_portrait(512)

    def face_txt2img(self, fp, ref, weight):
        if not self.ok:
            return None
        self.used.append(("redraw", round(weight, 3), fp.meta["alter"]))
        return fake_portrait(512)

    def img2img(self, fp, init, strength, **kw):
        self.used.append("img2img")
        return fake_portrait(512)


def test_tattoo_levels_and_rare_face_tattoo():
    assert "tattoo" in tattoo_text(1, 1) and ":1.35)" in tattoo_text(1, 1)
    assert "several black ink tattoos on the neck" in tattoo_text(1, 2)
    assert "heavily tattooed neck" in tattoo_text(1, 3)
    faces = sum("face tattoos" in tattoo_text(s, 3) for s in range(2000))
    assert 150 < faces < 450                                   # selten, aber vorhanden (~15 %)
    assert not any("face tattoos" in tattoo_text(s, 1) for s in range(500))
    assert tattoo_text(77, 3) == tattoo_text(77, 3)            # gleich beim Altern
    o = FaceOptions(personality="Unsportlich (Unsporting)", personality_strength="Dezent", age_min=20, age_max=20)
    weak = [build_prompt(o, seed=s).meta["tattoo"] for s in range(40)]
    assert not any("heavily" in x for x in weak)


def test_tattoo_raises_cfg_and_uses_tattoo_lora():
    sess = Session(loras=["ip-adapter-faceid-plusv2_sdxl_lora", "neck_tattoo_xl"])
    be = StableDiffusionWebUIBackend(BackendSettings(), session=sess)
    o = FaceOptions(personality="Unsportlich (Unsporting)", personality_strength="Deutlich", age_min=20, age_max=20)
    be.generate(build_prompt(o, seed=5))
    p = sess.calls[-1][1]
    assert p["cfg_scale"] == TATTOO_CFG and p["steps"] == 8
    assert "<lora:neck_tattoo_xl:" in p["prompt"] and "text, " not in p["negative_prompt"]
    be.generate(build_prompt(FaceOptions(personality="Ausgewogen (Balanced)"), seed=5))
    assert sess.calls[-1][1]["cfg_scale"] == 1.5                # ohne Tattoo wie bisher


def test_face_txt2img_sends_faceid_unit():
    sess = Session(loras=["ip-adapter-faceid-plusv2_sdxl_lora"])
    be = StableDiffusionWebUIBackend(BackendSettings(faceid=True), session=sess)
    out = be.face_txt2img(build_prompt(FaceOptions(), seed=3, age=30), fake_portrait(256), 0.8)
    assert out is not None
    mode, p = [c for c in sess.calls if c[0] in ("txt2img", "img2img")][-1]
    assert mode == "txt2img" and "init_images" not in p
    assert p["alwayson_scripts"]["ControlNet"]["args"][0]["weight"] == 0.8
    assert "neu gezeichnet" in be.last_settings
    off = StableDiffusionWebUIBackend(BackendSettings(faceid=False), session=Session())
    assert off.face_txt2img(build_prompt(FaceOptions(), seed=3), fake_portrait(256), 0.8) is None


def test_own_ageing_is_redrawn_with_faceid(tmp_path):
    be = Fake()
    gen = Generator(BackendSettings(), ProcessOptions(), tmp_path, backend=be)
    f = gen.run_jobs([Job(FaceOptions(age_min=16, age_max=16), seed=9)])[0]
    jobs = aging_jobs(load_face(f.path), [20, 35])
    assert all(j.redraw for j in jobs)
    gen.run_jobs(jobs)
    redraws = [u for u in be.used if isinstance(u, tuple)]
    assert [r[2] for r in redraws] == [20, 35]
    assert redraws[0][1] > redraws[1][1] >= 0.7                 # großer Abstand: weniger FaceID
    be2 = Fake(faceid_ok=False)                                  # ohne Erweiterung: bisheriger Weg
    Generator(BackendSettings(), ProcessOptions(), tmp_path, backend=be2).run_jobs(aging_jobs(load_face(f.path), [25]))
    assert be2.used == ["img2img"]


def test_age_cues_get_stronger():
    p30 = build_prompt(FaceOptions(), seed=1, age=31).prompt
    p35 = build_prompt(FaceOptions(), seed=1, age=35).prompt
    assert "early thirties:1.25)" in p30 and "mid thirties:1.3)" in p35


def test_player_list_saves_id_png_with_name_and_ageing_replaces(tmp_path):
    gen = Generator(BackendSettings(), ProcessOptions(), tmp_path, backend=Fake(), overwrite=True)
    f = gen.run_jobs([Job(FaceOptions(age_min=18, age_max=18), seed=4, filename="2000123456",
                          player_name="Bara Sapoko Ndiaye")])[0]
    assert f.path.name == "2000123456.png" and is_id_name(f.path.stem)
    face = load_face(f.path)
    assert face.player_name == "Bara Sapoko Ndiaye"
    jobs = aging_jobs(face, [19, 22])
    low = min(jobs, key=lambda j: j.age)
    assert low.out_path == f.path and low.backup_old
    other = max(jobs, key=lambda j: j.age)
    assert other.out_path is None and other.filename != "2000123456"
    gen.run_jobs(jobs)
    aged = load_face(f.path)
    assert aged.prompt.meta["alter"] == 19 and aged.player_name == "Bara Sapoko Ndiaye"
    backups = list((tmp_path / BACKUP_DIR / "Gealtert").glob("2000123456_18J_*.png"))
    assert len(backups) == 1
    assert not is_id_name("Bara Sapoko Ndiaye") and not is_id_name("123")


def test_settings_v6_switches_list_to_uid(tmp_path):
    path = tmp_path / "einstellungen.json"
    path.write_text(json.dumps({"version": 5, "list_name_mode": "Name"}), encoding="utf-8")
    s = settings_mod.load(path)
    assert s.list_name_mode == "UID" and s.version == 6
