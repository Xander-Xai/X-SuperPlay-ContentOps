#!/usr/bin/env python3
"""Policy-compatible Manim extensions for Issue #462: 5 extra scenes, sub_beats, TinyTeX probe.

Hermetic offline contract only: AST checks + stub-Manim construct checks + pure
helpers. No Manim runtime, no LaTeX invocation, no network, no real render.
Real Manim/LaTeX render verification is explicitly NOT_RUN here.

Run: python tests/test_manim_extensions.py
"""
from __future__ import annotations

import ast
import importlib
import json
import sys
import tempfile
import types
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media import animation_backend as ab  # noqa: E402
import manim_render  # noqa: E402

DNA = json.loads((ROOT / "config" / "accounts" / "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
PALETTE = ab.palette_from_dna(DNA)
SOURCE = {"source_ref_id": "definition_source", "sha256": "a" * 64}

EXTRA_SCENES = {
    "formula_derivation": "FormulaDerivationScene",
    "formula_focus": "FormulaFocusScene",
    "cycle_graph": "CycleGraphScene",
    "algorithm_diagram": "AlgorithmDiagramScene",
    "math_graph": "MathGraphScene",
}
ALL_MANIM_TEMPLATES = {
    "math_formula_reveal": "MathFormulaReveal",
    "attention_matrix_flow": "AttentionMatrixFlow",
    **EXTRA_SCENES,
}


# --- deterministic Manim stub (no MathTex/Tex, no cairo, no LaTeX) -----------

class _Vec:
    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __mul__(self, factor):
        return _Vec(self.x * factor, self.y * factor, self.z * factor)

    __rmul__ = __mul__

    def __truediv__(self, factor):
        return _Vec(self.x / factor, self.y / factor, self.z / factor)

    def __neg__(self):
        return _Vec(-self.x, -self.y, -self.z)

    def __add__(self, other):
        return _Vec(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other):
        return self + (-other)


class _StubMobject:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.width = 0.5
        self.height = 0.25
        self._children = []
        self._scale = 1.0
        self.scale_history = []

    @property
    def animate(self):
        return self

    def __len__(self):
        return 1

    def __bool__(self):
        return len(self) > 0

    def __iter__(self):
        return iter(self._children)

    def add(self, *mobjects):
        self._children.extend(mobjects)
        return self

    def scale(self, factor):
        self._scale *= float(factor)
        self.scale_history.append(self._scale)
        return self

    def scale_to_fit_width(self, width):
        return self

    def scale_to_fit_height(self, height):
        return self

    def move_to(self, target, **kwargs):
        return self

    def next_to(self, target, **kwargs):
        return self

    def to_edge(self, direction, **kwargs):
        return self

    def shift(self, *vectors):
        return self

    def arrange(self, *args, **kwargs):
        return self

    def set_stroke(self, *args, **kwargs):
        return self

    def set_fill(self, *args, **kwargs):
        return self

    def set_opacity(self, *args, **kwargs):
        return self

    def set_color(self, *args, **kwargs):
        return self

    def align_to(self, *args, **kwargs):
        return self


class _StubVGroup(_StubMobject):
    def __init__(self, *mobjects, **kwargs):
        super().__init__(*mobjects, **kwargs)
        self._children = list(mobjects)

    def __len__(self):
        return len(self._children)


class _StubCamera(_StubMobject):
    background_color = "#123456"


class _StubConfig:
    frame_height = 8.0
    frame_width = 4.5


class _StubScene:
    def __init__(self):
        self.camera = _StubCamera()
        self.camera.frame = _StubMobject()
        self.mobjects = []
        self.play_calls = []
        self.wait_calls = []

    def add(self, *mobjects):
        self.mobjects.extend(mobjects)

    def remove(self, *mobjects):
        for item in mobjects:
            if item in self.mobjects:
                self.mobjects.remove(item)

    def play(self, *animations, **kwargs):
        self.play_calls.append((animations, kwargs))

    def wait(self, *args, **kwargs):
        self.wait_calls.append((args, kwargs))


class _StubMovingCameraScene(_StubScene):
    pass


def _fake_manim_module():
    module = types.ModuleType("manim")
    module.config = _StubConfig()
    module.Scene = _StubScene
    module.MovingCameraScene = _StubMovingCameraScene
    for name in (
        "Text", "Rectangle", "RoundedRectangle", "VGroup", "Arrow", "Line",
        "Dot", "Circle", "FadeIn", "FadeOut", "GrowArrow", "Create", "Indicate",
    ):
        setattr(module, name, type(name, (_StubMobject,), {}))
    module.VGroup = _StubVGroup
    module.UP, module.DOWN, module.LEFT, module.RIGHT = (
        _Vec(0, 1), _Vec(0, -1), _Vec(-1, 0), _Vec(1, 0),
    )
    module.ORIGIN = _Vec()
    return module


@contextmanager
def _manim_scenes_module():
    saved_manim = sys.modules.get("manim")
    saved_scenes = sys.modules.get("manim_scenes")
    sys.modules["manim"] = _fake_manim_module()
    sys.modules.pop("manim_scenes", None)
    try:
        yield importlib.import_module("manim_scenes")
    finally:
        sys.modules.pop("manim_scenes", None)
        if saved_manim is None:
            sys.modules.pop("manim", None)
        else:
            sys.modules["manim"] = saved_manim
        if saved_scenes is not None:
            sys.modules["manim_scenes"] = saved_scenes


def _props(**overrides):
    data = {
        "title": "机制拆解",
        "headline": "机制拆解",
        "terms": ["Score", "=", "Q · K"],
        "steps": [{"expr": "Score = Q · K", "note": "点积"}, {"expr": "Attn = softmax(Score) · V", "note": "加权"}],
        "formula_steps": [{"expr": "Score = Q · K", "note": "点积"}],
        "focus_terms": [{"symbol": "Q", "meaning": "查询"}],
        "variables": [{"symbol": "Q", "meaning": "查询"}],
        "nodes": ["输入", "变换", "输出"],
        "edges": [{"from": 0, "to": 1}, {"from": 1, "to": 2}],
        "points": [{"x": 0, "y": 0}, {"x": 1, "y": 1}, {"x": 2, "y": 0}],
        "definition_source": SOURCE,
        "palette": dict(PALETTE),
        "duration_s": 4.0,
    }
    data.update(overrides)
    return data


# --- 5 extra scenes + single contract ---------------------------------------

def test_five_extra_scenes_share_the_single_manifest_and_render_contract():
    source = (ROOT / "scripts" / "manim_scenes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    for name, class_name in EXTRA_SCENES.items():
        assert class_name in classes, f"missing scene class {class_name}"
        assert [ast.unparse(base) for base in classes[class_name].bases] == ["TokenizedScene"]
        calls = {
            node.func.attr for node in ast.walk(classes[class_name])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert "setup_tokens" in calls
        assert manim_render.SCENE_CLASS[name] == class_name
        assert ab.MANIM_TEMPLATES.__contains__(name)
        assert ab.TEMPLATES[name] == {"composition": class_name, "backend": "manim"}
        assert name in ab.CAPABILITY_TEMPLATES["manim"]
    assert len(ab.MANIM_TEMPLATES) == len(ALL_MANIM_TEMPLATES)
    assert set(manim_render.SCENE_CLASS) == set(ALL_MANIM_TEMPLATES)


def test_extended_scenes_stay_pango_vector_only_without_engine_router():
    source = (ROOT / "scripts" / "manim_scenes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = set()
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
    assert not ({"MathTex", "Tex", "TransformMatchingTex"} & (imported | called))
    for path in (
        ROOT / "scripts" / "manim_scenes.py",
        ROOT / "scripts" / "manim_render.py",
        ROOT / "src" / "contentops" / "media" / "animation_backend.py",
    ):
        text = path.read_text(encoding="utf-8")
        assert "engine_router" not in text
        assert "engine_registry.json" not in text


def test_extra_scenes_construct_hermetically_with_trusted_props():
    for template, class_name in EXTRA_SCENES.items():
        with _manim_scenes_module() as scenes:
            props = _props()
            scene = getattr(scenes, class_name)()
            with mock.patch.object(scenes, "_load_props", return_value=props):
                scene.construct()
            assert scene.camera.background_color == PALETTE["bg"], template
            assert scene.play_calls, f"{template} produced no motion"
            assert scene.mobjects, f"{template} produced no visual"


def test_formula_focus_scene_renders_trusted_symbol_and_meaning():
    with _manim_scenes_module() as scenes:
        created = []
        original_text = scenes.Text

        def recording_text(*args, **kwargs):
            created.append(str(args[0]) if args else str(kwargs.get("text", "")))
            return original_text(*args, **kwargs)

        scenes.Text = recording_text
        scene = scenes.FormulaFocusScene()
        with mock.patch.object(scenes, "_load_props", return_value=_props()):
            scene.construct()
    assert any("Q" in text and "查询" in text for text in created), created


def test_formula_focus_camera_zoom_is_bounded_and_restored():
    with _manim_scenes_module() as scenes:
        props = _props(
            focus_terms=[{"symbol": s, "meaning": m} for s, m in
                         (("Q", "查询"), ("K", "键"), ("V", "值"), ("S", "分数"))],
        )
        scene = scenes.FormulaFocusScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            scene.construct()
        zoom_history = scene.camera.frame.scale_history
    # Four focus steps must each set the same absolute zoom, not compound to 0.78**4.
    assert zoom_history[:4] == [0.78, 0.78, 0.78, 0.78], zoom_history
    # The closing scale(1.0) must actually restore the frame, not multiply by 1.0.
    assert scene.camera.frame._scale == 1.0, zoom_history


def test_extra_scenes_fail_closed_when_trusted_data_missing():
    for template, class_name in EXTRA_SCENES.items():
        key = {
            "formula_derivation": "steps",
            "formula_focus": "steps",
            "cycle_graph": "nodes",
            "algorithm_diagram": "nodes",
            "math_graph": "points",
        }[template]
        with _manim_scenes_module() as scenes:
            props = _props()
            props.pop(key, None)
            props.pop("terms", None)
            props.pop("formula_steps", None)
            scene = getattr(scenes, class_name)()
            with mock.patch.object(scenes, "_load_props", return_value=props):
                try:
                    scene.construct()
                except RuntimeError as exc:
                    assert "trusted" in str(exc).lower() or key in str(exc).lower(), template
                else:
                    raise AssertionError(f"{template} invented visuals without trusted data")


def test_extra_scene_planning_requires_definition_source_and_rejects_visual_overrides():
    payload = _props()
    for template in EXTRA_SCENES:
        plan = ab.plan_clip(
            account_id=ab.ACCOUNT_FUTURE, template=template, placement_id="p",
            asset_id="a", duration_s=4.0, props=payload, backend="manim", dna=DNA,
        )
        assert plan["composition"] == EXTRA_SCENES[template]
        assert plan["generated"] is True and plan["evidence_capable"] is False
        for bad in (
            {**payload, "definition_source": None},
            {**payload, "style_variants": "#FF0000"},
            {**payload, "palette_override": "#FF0000"},
        ):
            try:
                ab.plan_clip(
                    account_id=ab.ACCOUNT_FUTURE, template=template, placement_id="p",
                    asset_id="a", props=bad, backend="manim", dna=DNA,
                )
            except ab.AnimationError as exc:
                assert exc.code in ("PROPS", "DNA_VISUAL")
            else:
                raise AssertionError(f"{template} accepted an unbound or overridden visual")


def test_extra_scene_planning_rejects_unusable_trusted_entries():
    payloads = {
        "formula_derivation": {**_props(), "steps": [{}], "formula_steps": [], "terms": []},
        "formula_focus": {**_props(), "steps": [{"note": "无公式"}], "formula_steps": []},
        "cycle_graph": {**_props(), "nodes": ["", "  "]},
        "algorithm_diagram": {**_props(), "nodes": [{}]},
        "math_graph": {**_props(), "points": [{"x": 0, "y": 1}], "series": []},
    }
    for template, payload in payloads.items():
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template=template, placement_id="p",
                asset_id="a", duration_s=4.0, props=payload, backend="manim", dna=DNA,
            )
        except ab.AnimationError as exc:
            assert exc.code == "PROPS", (template, exc.code)
        else:
            raise AssertionError(f"{template} planned unusable trusted entries")
    non_numeric = {**_props(), "points": [{"x": "a", "y": 1}, {"x": 1, "y": 2}], "series": []}
    try:
        ab.plan_clip(
            account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
            asset_id="a", duration_s=4.0, props=non_numeric, backend="manim", dna=DNA,
        )
    except ab.AnimationError as exc:
        assert exc.code == "PROPS"
    else:
        raise AssertionError("math_graph planned non-numeric coordinates")


# --- build_manim_sub_beats + validate_manim_sub_beats ------------------------

def test_build_manim_sub_beats_anchors_long_beats_without_gaps():
    assert ab.build_manim_sub_beats(4000, {"steps": ["a", "b"]}) == []
    beats = ab.build_manim_sub_beats(6500, {"steps": ["第一步", "第二步", "第三步"]})
    assert len(beats) >= 2
    assert beats[0]["at_ms"] == 0
    assert beats[-1]["at_ms"] < 6500
    assert all(0 <= row["at_ms"] <= 6500 for row in beats)
    assert all(row["action"] in ab.VALID_SUB_BEAT_ACTIONS for row in beats)
    assert {row["label"] for row in beats} <= {"第一步", "第二步", "第三步"}
    assert ab.validate_manim_sub_beats(6500, beats)
    fallback = ab.build_manim_sub_beats(7000, {"headline": "注意力"})
    assert len(fallback) >= 2 and all(row["label"].startswith("注意力") for row in fallback)


def test_long_manim_beats_require_time_anchored_sub_beats_in_plan_clip():
    base = _props()
    attention = {
        **base,
        "tokens": ["我", "查", "到", "答案"],
        "matrix": [[0.1, 0.6, 0.2, 0.1], [0.15, 0.15, 0.55, 0.15],
                   [0.25, 0.25, 0.2, 0.3], [0.05, 0.1, 0.15, 0.7]],
        "labels": ["行=查询"],
    }
    payloads = {
        "math_formula_reveal": base,
        "attention_matrix_flow": attention,
        **{name: base for name in EXTRA_SCENES},
    }
    for template, payload in payloads.items():
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template=template, placement_id="p",
                asset_id="a", duration_s=6.0, props=payload, backend="manim", dna=DNA,
            )
        except ab.AnimationError as exc:
            assert exc.code == "SUB_BEATS", (template, exc.code)
        else:
            raise AssertionError(f"{template} accepted a >4s beat without sub_beats")
        beats = ab.build_manim_sub_beats(6000, payload)
        plan = ab.plan_clip(
            account_id=ab.ACCOUNT_FUTURE, template=template, placement_id="p",
            asset_id="a", duration_s=6.0, props={**payload, "sub_beats": beats},
            backend="manim", dna=DNA,
        )
        assert plan["duration_s"] == 6.0


def test_validate_manim_sub_beats_rejects_missing_or_sparse_anchors():
    try:
        ab.validate_manim_sub_beats(6500, [])
    except ab.AnimationError as exc:
        assert exc.code == "SUB_BEATS"
    else:
        raise AssertionError("long beat without sub_beats was accepted")
    for bad in (
        [{"at_ms": 0, "action": "highlight"}, {"at_ms": 6000, "action": "highlight"}],
        [{"action": "highlight"}],
        [{"at_ms": 100, "action": "teleport"}],
        [{"at_ms": 9999, "action": "highlight"}],
        [{"at_ms": "soon", "action": "highlight"}],
        [{"at_ms": 100, "action": "highlight", "target_index": "nope"}],
        "not-a-list",
    ):
        try:
            ab.validate_manim_sub_beats(6500, bad)
        except ab.AnimationError as exc:
            assert exc.code == "SUB_BEATS"
        else:
            raise AssertionError(f"invalid sub_beats accepted: {bad!r}")


# --- TinyTeX probe (capability only; LaTeX is never required or invoked) -----

def test_tinytex_probe_prefers_tinytex_and_reports_absence_honestly():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bin_dir = root / ".runtime" / "tinytex" / "bin" / "windows"
        bin_dir.mkdir(parents=True)
        for tool in ("latex", "xelatex", "dvisvgm"):
            (bin_dir / f"{tool}.exe").write_bytes(b"")
        clean_env = {
            "APPDATA": "",
            "CONTENTOPS_TEX_BIN": "",
            "HOME": str(root / "nohome"),
            "USERPROFILE": str(root / "nohome"),
        }
        with mock.patch.dict("os.environ", clean_env, clear=False), mock.patch.object(
                manim_render.shutil, "which", return_value=None):
            info = manim_render.resolve_manim_tex_bins(root, {})
            assert info["mathtex_latex_available"] is True
            assert info["source"] == "tinytex:.runtime/tinytex/bin/windows"
            assert info["dvisvgm"] and info["latex"] and info["xelatex"]
            assert Path(info["bin_dir"]) == bin_dir.resolve()
            empty = manim_render.resolve_manim_tex_bins(root / "missing", {})
            assert empty["mathtex_latex_available"] is False
            assert empty["bin_dir"] is None
            assert empty["source"] is None


def test_tinytex_probe_honors_env_override_and_never_requires_latex():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env_dir = root / "custom-tex"
        env_dir.mkdir()
        for tool in ("pdflatex", "dvisvgm"):
            (env_dir / f"{tool}.exe").write_bytes(b"")
        clean_env = {
            "APPDATA": "",
            "HOME": str(root / "nohome"),
            "USERPROFILE": str(root / "nohome"),
            "CONTENTOPS_TEX_BIN": str(env_dir),
        }
        with mock.patch.dict("os.environ", clean_env, clear=False), mock.patch.object(
                manim_render.shutil, "which", return_value=None):
            info = manim_render.resolve_manim_tex_bins(root, {"tex_env_var": "CONTENTOPS_TEX_BIN"})
        assert info["mathtex_latex_available"] is True
        assert info["source"] == "env:CONTENTOPS_TEX_BIN"
        assert info["latex"] and info["dvisvgm"] and info["xelatex"] is None

        probe_env = {**clean_env, "CONTENTOPS_TEX_BIN": ""}
        with mock.patch.dict("os.environ", probe_env, clear=False), mock.patch.object(
                manim_render.shutil, "which", return_value=None):
            probe = manim_render.tinytex_probe()
    assert probe["latex_required"] is False
    assert probe["mathtex_latex_available"] is False
    assert probe["bin_dir"] is None and probe["source"] is None


def test_environment_probe_exposes_tinytex_capability_without_enabling_latex():
    fake_tex = {
        "bin_dir": None, "latex": None, "xelatex": None, "dvisvgm": None,
        "source": None, "mathtex_latex_available": False, "latex_required": False,
    }
    proc = types.SimpleNamespace(returncode=1, stdout="", stderr="MANIM_VENV_MISSING")
    with mock.patch.object(manim_render, "resolve_manim_tex_bins", return_value=fake_tex), \
            mock.patch.object(manim_render, "hidden_run", return_value=proc):
        probe = manim_render.environment_probe()
    assert probe["manim"] is False
    assert probe["mathtex_latex_available"] is False
    assert probe["tex_source"] is None and probe["tex_bin_dir"] is None
    assert probe["latex_required"] is False
    assert probe["tex_bins"] == fake_tex


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "Manim extensions")


if __name__ == "__main__":
    raise SystemExit(main())
