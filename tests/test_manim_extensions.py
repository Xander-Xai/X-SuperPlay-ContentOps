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

    def next_to(self, target, *args, **kwargs):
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
        self.event_log = []
        self.elapsed_s = 0.0

    def add(self, *mobjects):
        self.mobjects.extend(mobjects)

    def remove(self, *mobjects):
        for item in mobjects:
            if item in self.mobjects:
                self.mobjects.remove(item)

    def play(self, *animations, **kwargs):
        self.play_calls.append((animations, kwargs))
        run_time = kwargs.get("run_time", 1.0)
        try:
            run_time = float(run_time)
        except (TypeError, ValueError):
            run_time = 0.0
        self.event_log.append(("play", self.elapsed_s, run_time))
        self.elapsed_s += run_time

    def wait(self, *args, **kwargs):
        self.wait_calls.append((args, kwargs))
        duration = args[0] if args else kwargs.get("duration", 0.0)
        try:
            duration = float(duration or 0.0)
        except (TypeError, ValueError):
            duration = 0.0
        self.event_log.append(("wait", self.elapsed_s, duration))
        self.elapsed_s += duration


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
            assert scene.elapsed_s <= 4.0 + 1e-6, (template, scene.elapsed_s)


def test_sub_beat_anchors_preserve_at_ms_action_and_target_index():
    props = _props(
        sub_beats=[
            {"at_ms": 3000, "action": "focus", "target_index": 2, "label": "third"},
            {"at_ms": 0, "action": "reveal", "target_index": 0, "label": "first"},
            {"at_ms": 1500, "action": "trace", "target_index": 1, "label": "second"},
        ],
    )
    with _manim_scenes_module() as scenes:
        scene = scenes.TokenizedScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            scene.setup_tokens()
        anchors = scene._sub_beat_anchors_s()
    assert [row["at_s"] for row in anchors] == [0.0, 1.5, 3.0]
    assert [row["action"] for row in anchors] == ["reveal", "trace", "focus"]
    assert [row["target_index"] for row in anchors] == [0, 1, 2]


def test_extra_scenes_respect_duration_budget_within_stub_elapsed():
    for duration in (4.0, 6.0, 8.0):
        props = _props(duration_s=duration)
        if duration > ab.MAX_MANIM_STATIC_SUB_BEAT_MS / 1000.0:
            props["sub_beats"] = ab.build_manim_sub_beats(int(duration * 1000), props)
        for template, class_name in EXTRA_SCENES.items():
            with _manim_scenes_module() as scenes:
                scene = getattr(scenes, class_name)()
                with mock.patch.object(scenes, "_load_props", return_value=props):
                    scene.construct()
                assert scene.play_calls, template
                assert scene.elapsed_s <= duration + 1e-6, (template, duration, scene.elapsed_s)


def test_extra_scenes_honor_sub_beat_anchors_and_max_counts_within_budget():
    for duration in (6.0, 8.0):
        props = _props(
            duration_s=duration,
            steps=[{"expr": f"Step {i} = x{i}", "note": f"note {i}"} for i in range(5)],
            formula_steps=[{"expr": f"Step {i} = x{i}", "note": f"note {i}"} for i in range(5)],
            focus_terms=[{"symbol": s, "meaning": m} for s, m in
                         (("Q", "查询"), ("K", "键"), ("V", "值"), ("S", "分数"))],
            nodes=[f"节点{i}" for i in range(6)],
            points=[{"x": i, "y": (i * 7) % 5} for i in range(ab.MAX_MANIM_GRAPH_POINTS)],
        )
        props["sub_beats"] = ab.build_manim_sub_beats(int(duration * 1000), props)
        for template, class_name in EXTRA_SCENES.items():
            with _manim_scenes_module() as scenes:
                scene = getattr(scenes, class_name)()
                with mock.patch.object(scenes, "_load_props", return_value=props):
                    scene.construct()
                assert scene.play_calls, template
                assert scene.elapsed_s <= duration + 1e-6, (template, duration, scene.elapsed_s)
                assert scene.elapsed_s >= duration * 0.5, (template, duration, scene.elapsed_s)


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


def test_math_graph_rejects_bool_non_finite_and_excess_points():
    bad_points = (
        [{"x": True, "y": 0}, {"x": 1, "y": 2}, {"x": 3, "y": 4}],
        [{"x": 0, "y": 1}, {"x": 2, "y": False}, {"x": 3, "y": 4}],
        [{"x": float("nan"), "y": 0}, {"x": 1, "y": 2}, {"x": 3, "y": 4}],
        [{"x": 0, "y": 1}, {"x": float("inf"), "y": 2}, {"x": 3, "y": 4}],
        [{"x": i, "y": i} for i in range(ab.MAX_MANIM_GRAPH_POINTS + 1)],
    )
    for points in bad_points:
        payload = {**_props(), "points": points, "series": []}
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
                asset_id="a", duration_s=4.0, props=payload, backend="manim", dna=DNA,
            )
        except ab.AnimationError as exc:
            assert exc.code == "PROPS", (points[:2], exc.code)
        else:
            raise AssertionError(f"math_graph planned invalid points: {points[:2]!r}")

    for points in (
        [{"x": True, "y": 0}, {"x": 1, "y": 2}],
        [{"x": 0, "y": 1}, {"x": float("nan"), "y": 2}],
    ):
        with _manim_scenes_module() as scenes:
            props = _props(points=points, series=[], duration_s=4.0)
            scene = scenes.MathGraphScene()
            with mock.patch.object(scenes, "_load_props", return_value=props):
                try:
                    scene.construct()
                except RuntimeError as exc:
                    assert "finite" in str(exc).lower() or "trusted" in str(exc).lower()
                else:
                    raise AssertionError(f"MathGraphScene accepted invalid points: {points!r}")


def test_e2e_fixture_specs_declare_valid_sub_beats_and_plan():
    specs_dir = ROOT / "projects" / "e2e-p3-manim" / "specs"
    for name in ("math01", "attn01"):
        raw = json.loads((specs_dir / f"{name}.json").read_text(encoding="utf-8"))
        props = dict(raw.get("props") or {})
        duration_s = float(raw["duration_s"])
        if duration_s > ab.MAX_MANIM_STATIC_SUB_BEAT_MS / 1000.0:
            assert props.get("sub_beats"), f"{name}.json declares a >4s beat without sub_beats"
            assert ab.validate_manim_sub_beats(int(duration_s * 1000), props["sub_beats"])
        plan = ab.plan_clip(
            account_id=ab.ACCOUNT_FUTURE, template=raw["template"],
            placement_id=name, asset_id=name, duration_s=duration_s,
            props={**props, "palette": PALETTE}, backend="manim", dna=DNA,
        )
        assert plan["duration_s"] == duration_s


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


def test_validate_manim_sub_beats_rejects_weakened_gap_limits():
    short = [{"at_ms": 0, "action": "highlight"}, {"at_ms": 3500, "action": "highlight"}]
    for bad in (0, -5, ab.MAX_MANIM_STATIC_SUB_BEAT_MS + 1, True):
        try:
            ab.validate_manim_sub_beats(4000, short, max_gap_ms=bad)
        except ab.AnimationError as exc:
            assert exc.code == "SUB_BEATS", bad
        else:
            raise AssertionError(f"max_gap_ms={bad!r} was accepted")
    beats = ab.build_manim_sub_beats(6500, {"steps": ["a", "b"]})
    try:
        ab.validate_manim_sub_beats(6500, beats, max_gap_ms=10000)
    except ab.AnimationError as exc:
        assert exc.code == "SUB_BEATS"
    else:
        raise AssertionError("a 10s max_gap_ms weakened the 4.0s gap invariant")
    assert ab.validate_manim_sub_beats(6500, beats, max_gap_ms=3500)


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
                manim_render.shutil, "which", return_value=None), mock.patch.object(
                manim_render, "ROOT", root), mock.patch.object(
                manim_render, "LOCK_PATH", root / "runtime" / "manim.lock.json"):
            probe = manim_render.tinytex_probe()
    assert probe["latex_required"] is False
    assert probe["mathtex_latex_available"] is False
    assert probe["bin_dir"] is None and probe["source"] is None


def test_tinytex_home_bin_uses_host_platform_suffix():
    for platform, expected in (
        ("win32", "windows"),
        ("darwin", "universal-darwin"),
        ("linux", "x86_64-linux"),
    ):
        with mock.patch.object(manim_render.sys, "platform", platform):
            assert manim_render._host_tinytex_bin() == expected, platform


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


def test_sub_beat_actions_fire_at_declared_at_ms_not_early_slot():
    props = _props(
        duration_s=5.0,
        sub_beats=[
            {"at_ms": 2667, "action": "focus", "target_index": 0},
            {"at_ms": 4000, "action": "highlight", "target_index": 1},
            {"at_ms": 4900, "action": "reveal", "target_index": 2},
        ],
    )
    with _manim_scenes_module() as scenes:
        scene = scenes.TokenizedScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            scene.setup_tokens()
        targets = [scenes.VGroup() for _ in range(3)]
        scene.play_timed(scenes.FadeIn(targets[0]), run_time=0.4)
        scene.event_log.clear()
        scene.run_sub_beat_actions(targets, budget_s=4.6)
        plays = [t for kind, t, _ in scene.event_log if kind == "play"]
        assert plays, scene.event_log
        assert abs(plays[0] - 2.667) < 0.05, plays
        assert scene.elapsed_s <= 5.0 + 1e-6


def test_sub_beat_actions_past_anchor_execute_immediately_without_negative_wait():
    props = _props(
        duration_s=5.0,
        sub_beats=[{"at_ms": 2667, "action": "highlight", "target_index": 0}],
    )
    with _manim_scenes_module() as scenes:
        scene = scenes.TokenizedScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            scene.setup_tokens()
        target = scenes.VGroup()
        scene.play_timed(scenes.FadeIn(target), run_time=3.0)
        scene.event_log.clear()
        scene.run_sub_beat_actions([target], budget_s=1.5)
        waits = [value for kind, _, value in scene.event_log if kind == "wait"]
        assert all(value >= 0 for value in waits), waits
        plays = [(t, rt) for kind, t, rt in scene.event_log if kind == "play"]
        assert plays and abs(plays[0][0] - 3.0) < 1e-6, plays
        assert plays[0][1] > 0
        assert scene.elapsed_s <= 5.0 + 1e-6


def test_legacy_scenes_route_all_animation_through_timed_helpers():
    source = (ROOT / "scripts" / "manim_scenes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    for name in ("MathFormulaReveal", "AttentionMatrixFlow"):
        attr_calls = {
            node.func.attr for node in ast.walk(classes[name])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert not (attr_calls & {"play", "wait"}), (name, attr_calls & {"play", "wait"})
        assert "finish_to_duration" in attr_calls, name


def test_legacy_scenes_stay_within_duration_and_honor_sub_beats():
    attn_raw = json.loads(
        (ROOT / "projects" / "e2e-p3-manim" / "specs" / "attn01.json").read_text(encoding="utf-8")
    )
    attn_props = {
        **attn_raw["props"],
        "palette": dict(PALETTE),
        "duration_s": attn_raw["duration_s"],
    }
    with _manim_scenes_module() as scenes:
        calls = []
        original = scenes.TokenizedScene._anchor_action

        def recording(self, target, action, run_time):
            calls.append((action, run_time))
            return original(self, target, action, run_time)

        scene = scenes.AttentionMatrixFlow()
        with mock.patch.object(scenes, "_load_props", return_value=attn_props), \
                mock.patch.object(scenes.TokenizedScene, "_anchor_action", recording):
            scene.construct()
        assert scene.elapsed_s <= 5.0 + 1e-6, scene.elapsed_s
        assert scene.elapsed_s >= 2.5, scene.elapsed_s
        assert [action for action, _ in calls] == ["reveal", "expand_node"], calls
        assert all(run_time > 0 for _, run_time in calls), calls

    math_props = _props(duration_s=4.0, sub_beats=[
        {"at_ms": 1200, "action": "focus", "target_index": 0},
    ])
    with _manim_scenes_module() as scenes:
        calls = []
        original = scenes.TokenizedScene._anchor_action

        def recording(self, target, action, run_time):
            calls.append((action, run_time))
            return original(self, target, action, run_time)

        scene = scenes.MathFormulaReveal()
        with mock.patch.object(scenes, "_load_props", return_value=math_props), \
                mock.patch.object(scenes.TokenizedScene, "_anchor_action", recording):
            scene.construct()
        assert scene.elapsed_s <= 4.0 + 1e-6, scene.elapsed_s
        assert [action for action, _ in calls] == ["focus"], calls


def test_formula_focus_label_matches_focused_target_index():
    props = _props(
        duration_s=4.0,
        steps=[
            {"expr": "Step 0 = x0", "note": "note 0"},
            {"expr": "Step 1 = x1", "note": ""},
        ],
        formula_steps=[{"expr": "Step 0 = x0", "note": "note 0"}],
        focus_terms=[
            {"symbol": "Q", "meaning": "查询"},
            {"symbol": "K", "meaning": "键"},
        ],
        sub_beats=[{"at_ms": 1000, "action": "focus", "target_index": 1, "label": "K"}],
    )
    with _manim_scenes_module() as scenes:
        created = []
        original_text = scenes.Text

        def recording_text(*args, **kwargs):
            created.append(str(args[0]) if args else str(kwargs.get("text", "")))
            return original_text(*args, **kwargs)

        scenes.Text = recording_text
        scene = scenes.FormulaFocusScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            scene.construct()
    assert any("K" in text and "键" in text for text in created), created
    assert not any("Q" in text and "查询" in text for text in created), created


def test_sub_beats_reject_boolean_anchors_and_targets():
    for bad in (
        [{"at_ms": True, "action": "highlight"}],
        [{"at_ms": False, "action": "highlight"}],
        [{"at_ms": 100, "action": "highlight", "target_index": True}],
        [{"at_ms": 100, "action": "highlight", "target_index": False}],
    ):
        try:
            ab.validate_manim_sub_beats(4000, bad)
        except ab.AnimationError as exc:
            assert exc.code == "SUB_BEATS", bad
        else:
            raise AssertionError(f"boolean sub_beat accepted: {bad!r}")
    for bad in (
        [{"at_ms": True, "action": "highlight"}],
        [{"at_ms": 100, "action": "highlight", "target_index": True}],
    ):
        props = _props(duration_s=4.0, sub_beats=bad)
        with _manim_scenes_module() as scenes:
            scene = scenes.TokenizedScene()
            with mock.patch.object(scenes, "_load_props", return_value=props):
                scene.setup_tokens()
            try:
                scene._sub_beat_anchors_s()
            except RuntimeError:
                pass
            else:
                raise AssertionError(f"scene accepted boolean sub_beat: {bad!r}")


def test_math_graph_fails_closed_on_bad_entries_and_every_nested_series():
    good = [{"x": 0, "y": 0}, {"x": 1, "y": 1}]
    bad_nested = [
        [{"x": 0, "y": 0}, {"x": 1, "y": float("nan")}],
        [{"x": 0, "y": 0}, {"x": 1, "y": "oops"}],
    ]
    bad_points = [
        [{"x": 0, "y": 0}, {"x": float("inf"), "y": "bad"}, {"x": 2, "y": 2}],
        [{"x": 0, "y": 0}, {"x": 1, "y": 1}, {"x": "bad", "y": 2}],
        [{"x": 0, "y": 0}, {"x": 1, "y": 1}, {"x": None, "y": 2}],
        [good] + [bad_nested[0]],
        [good] + [bad_nested[1]],
    ]
    for points in bad_points:
        payload = {**_props(), "points": points, "series": []}
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
                asset_id="a", duration_s=4.0, props=payload, backend="manim", dna=DNA,
            )
        except ab.AnimationError as exc:
            assert exc.code == "PROPS", (points, exc.code)
        else:
            raise AssertionError(f"math_graph planned invalid points: {points!r}")

        series_payload = {**_props(), "points": [], "series": points}
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
                asset_id="a", duration_s=4.0, props=series_payload, backend="manim", dna=DNA,
            )
        except ab.AnimationError as exc:
            assert exc.code == "PROPS", (points, exc.code)
        else:
            raise AssertionError(f"math_graph planned invalid series: {points!r}")

        with _manim_scenes_module() as scenes:
            props = _props(points=points, series=[], duration_s=4.0)
            scene = scenes.MathGraphScene()
            with mock.patch.object(scenes, "_load_props", return_value=props):
                try:
                    scene.construct()
                except RuntimeError as exc:
                    assert "finite" in str(exc).lower() or "trusted" in str(exc).lower()
                else:
                    raise AssertionError(f"MathGraphScene accepted invalid points: {points!r}")

            series_props = _props(points=[], series=points, duration_s=4.0)
            series_scene = scenes.MathGraphScene()
            with mock.patch.object(scenes, "_load_props", return_value=series_props):
                try:
                    series_scene.construct()
                except RuntimeError as exc:
                    assert "finite" in str(exc).lower() or "trusted" in str(exc).lower()
                else:
                    raise AssertionError(f"MathGraphScene accepted invalid series: {points!r}")

    nested_good = {**_props(), "points": [], "series": [good, [{"x": 0, "y": 0}, {"x": 2, "y": 1}]]}
    plan = ab.plan_clip(
        account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
        asset_id="a", duration_s=4.0, props=nested_good, backend="manim", dna=DNA,
    )
    assert plan["template"] == "math_graph"
    with _manim_scenes_module() as scenes:
        scene = scenes.MathGraphScene()
        with mock.patch.object(scenes, "_load_props", return_value=nested_good):
            scene.construct()
        assert scene.elapsed_s <= 4.0 + 1e-6


def test_sub_beats_reject_boolean_target_index_without_time_anchor():
    props = _props(duration_s=4.0, sub_beats=[{"target_index": True}])
    with _manim_scenes_module() as scenes:
        scene = scenes.FormulaFocusScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            try:
                scene.construct()
            except (RuntimeError, ValueError):
                pass
            else:
                raise AssertionError("FormulaFocusScene accepted boolean target_index without at_ms")
        token_scene = scenes.TokenizedScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            token_scene.setup_tokens()
        try:
            token_scene._sub_beat_anchors_s()
        except (RuntimeError, ValueError):
            pass
        else:
            raise AssertionError(
                "_sub_beat_anchors_s accepted boolean target_index without at_ms"
            )


def test_math_graph_rejects_second_series_exceeding_point_cap():
    good = [{"x": 0, "y": 0}, {"x": 1, "y": 1}]
    too_many = [{"x": i, "y": i} for i in range(ab.MAX_MANIM_GRAPH_POINTS + 1)]
    payload = {**_props(), "points": [], "series": [good, too_many]}
    try:
        ab.plan_clip(
            account_id=ab.ACCOUNT_FUTURE, template="math_graph", placement_id="p",
            asset_id="a", duration_s=4.0, props=payload, backend="manim", dna=DNA,
        )
    except ab.AnimationError as exc:
        assert exc.code == "PROPS", exc.code
    else:
        raise AssertionError("math_graph planned a second series over the point cap")
    with _manim_scenes_module() as scenes:
        props = _props(points=[], series=[good, too_many], duration_s=4.0)
        scene = scenes.MathGraphScene()
        with mock.patch.object(scenes, "_load_props", return_value=props):
            try:
                scene.construct()
            except RuntimeError as exc:
                assert "point" in str(exc).lower() or "trusted" in str(exc).lower()
            else:
                raise AssertionError(
                    "MathGraphScene accepted a second series over the point cap"
                )


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "Manim extensions")


if __name__ == "__main__":
    raise SystemExit(main())
