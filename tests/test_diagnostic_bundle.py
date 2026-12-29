"""Tests for redacted diagnostic bundles with cost/latency observations (OSS-05, #523).

Contract pinned here
--------------------
1. Empty dry-run emits ``contentops.diagnostic-bundle/v1`` with read-only,
   no-network, no-outbound, no-webhook flags, ``None`` measured totals (never
   ``0``), and zeroed redaction counts.
2. Strict allowlisting drops disallowed keys (``api_key``, ``cookie``,
   ``access_token``, ``raw_logs``, ``voice_id``, and unknown keys) and counts
   them in ``redaction_summary["dropped_fields"]``.
3. Synthetic secret tokens and URL credentials inside allowlisted text fields
   are replaced with ``"<REDACTED>"`` in default mode (``strict=False``) and
   refused with ``ValueError`` when ``strict=True``.
4. Synthetic Windows and POSIX host-local paths inside allowlisted text fields
   are replaced with ``"<PRIVATE_ROOT>"`` and counted in
   ``redaction_summary["paths_redacted"]``.
5. Cost and latency provenance stay honest: missing values force ``"unknown"``
   (never ``"measured"`` and never ``0``), and summary totals aggregate only
   ``measured`` values.
6. When no observation carries ``measured`` values, ``measured_cost_usd`` and
   ``measured_latency_ms`` remain ``None``.
7. Boolean and negative cost/latency metrics raise ``ValueError``.
8. Caller inputs are never mutated, and ``format_bundle`` renders a readable
   summary mentioning schema, mode, provenance, and redaction.

Zero network, zero real secrets, zero real user host paths.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.evidence import diagnostic_bundle  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def _expect_value_error(fn, label: str) -> None:
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(f"Expected ValueError for {label}")


@test
def test_schema_and_empty_dry_run() -> None:
    bundle = diagnostic_bundle.build_diagnostic_bundle()

    assert bundle["schema"] == "contentops.diagnostic-bundle/v1", bundle
    assert bundle["mode"] == "local_dry_run", bundle
    assert bundle["read_only"] is True, bundle
    assert bundle["network_called"] is False, bundle
    assert bundle["outbound_sent"] is False, bundle
    assert bundle["webhook_enabled"] is False, bundle
    assert bundle["generated_at"] == "unknown", bundle

    assert set(bundle["health"].keys()) == {
        "status",
        "checks_passed",
        "checks_failed",
        "notes",
    }, bundle["health"]
    assert set(bundle["gates"].keys()) == {
        "status",
        "blockers",
        "warnings",
        "notes",
    }, bundle["gates"]
    assert bundle["receipts"] == [], bundle["receipts"]
    assert bundle["observations"] == [], bundle["observations"]

    summary = bundle["observations_summary"]
    assert summary["total_steps"] == 0, summary
    assert summary["measured_cost_steps"] == 0, summary
    assert summary["estimated_cost_steps"] == 0, summary
    assert summary["unknown_cost_steps"] == 0, summary
    assert summary["measured_cost_usd"] is None, summary
    assert summary["measured_latency_steps"] == 0, summary
    assert summary["estimated_latency_steps"] == 0, summary
    assert summary["unknown_latency_steps"] == 0, summary
    assert summary["measured_latency_ms"] is None, summary

    redaction = bundle["redaction_summary"]
    assert redaction == {
        "dropped_fields": 0,
        "secrets_redacted": 0,
        "paths_redacted": 0,
        "findings_count": 0,
    }, redaction

    supplied = diagnostic_bundle.build_diagnostic_bundle(
        generated_at="2026-12-29T00:00:00Z"
    )
    assert supplied["generated_at"] == "2026-12-29T00:00:00Z", supplied
    print("[ok] 1. schema and empty dry-run defaults verified")


@test
def test_allowlist_drops_disallowed_fields_and_secrets() -> None:
    disallowed_values = {
        "api_key": "DUMMY_API_KEY_VALUE_001",
        "cookie": "DUMMY_COOKIE_VALUE_002",
        "access_token": "DUMMY_ACCESS_TOKEN_003",
        "raw_logs": "RAW_LOG_PAYLOAD_004",
        "voice_id": "SYNTHETIC_VOICE_ID_005",
        "unknown_health_key": "UNKNOWN_HEALTH_006",
        "unknown_gate_key": "UNKNOWN_GATE_007",
        "unknown_receipt_key": "UNKNOWN_RECEIPT_008",
    }

    bundle = diagnostic_bundle.build_diagnostic_bundle(
        health_summary={
            "status": "ok",
            "checks_passed": 3,
            "checks_failed": 0,
            "notes": ["all local checks green"],
            "api_key": disallowed_values["api_key"],
            "raw_logs": disallowed_values["raw_logs"],
            "unknown_health_key": disallowed_values["unknown_health_key"],
        },
        gate_summary={
            "status": "pass",
            "blockers": [],
            "warnings": ["manual review required"],
            "notes": ["gate summary ready"],
            "cookie": disallowed_values["cookie"],
            "access_token": disallowed_values["access_token"],
            "unknown_gate_key": disallowed_values["unknown_gate_key"],
        },
        receipt_summaries=[
            {
                "receipt_id": "rcpt-001",
                "platform": "wechat",
                "account": "x-superplay-1024",
                "action": "draft",
                "status": "ok",
                "summary": "offline draft verified",
                "timestamp": "2026-12-29T10:00:00Z",
                "voice_id": disallowed_values["voice_id"],
                "raw_logs": disallowed_values["raw_logs"],
                "unknown_receipt_key": disallowed_values["unknown_receipt_key"],
            }
        ],
    )

    assert set(bundle["health"].keys()) == {
        "status",
        "checks_passed",
        "checks_failed",
        "notes",
    }, bundle["health"]
    assert set(bundle["gates"].keys()) == {
        "status",
        "blockers",
        "warnings",
        "notes",
    }, bundle["gates"]
    assert len(bundle["receipts"]) == 1, bundle["receipts"]
    assert set(bundle["receipts"][0].keys()) == {
        "receipt_id",
        "platform",
        "account",
        "action",
        "status",
        "summary",
        "timestamp",
    }, bundle["receipts"][0]

    serialized = json.dumps(bundle, ensure_ascii=False)
    formatted = diagnostic_bundle.format_bundle(bundle)

    for key, val in disallowed_values.items():
        assert key not in serialized, f"disallowed key leaked in JSON: {key}"
        assert val not in serialized, f"disallowed value leaked in JSON: {val}"
        assert key not in formatted, f"disallowed key leaked in formatted output: {key}"
        assert val not in formatted, f"disallowed value leaked in formatted output: {val}"

    assert bundle["redaction_summary"]["dropped_fields"] > 0, bundle["redaction_summary"]
    assert (
        bundle["redaction_summary"]["findings_count"]
        >= bundle["redaction_summary"]["dropped_fields"]
    ), bundle["redaction_summary"]
    print("[ok] 2. allowlist drops disallowed fields and secret values")


@test
def test_secret_patterns_and_url_credentials_redacted_or_refused() -> None:
    sk_token = "sk-" + "A" * 24
    ghp_token = "ghp_" + "B" * 24
    cred_url = "https://user:pass@example.invalid/hook?api_key=SECRET123"

    health_summary = {
        "status": "warn",
        "checks_passed": 1,
        "checks_failed": 0,
        "notes": [f"provider token {sk_token}", f"repo token {ghp_token}"],
    }
    receipt_summaries = [
        {
            "receipt_id": "rcpt-secret",
            "platform": "douyin",
            "account": "x-superplay-1024",
            "action": "check",
            "status": "warn",
            "summary": f"webhook target {cred_url}",
            "timestamp": "2026-12-29T10:05:00Z",
        }
    ]

    bundle = diagnostic_bundle.build_diagnostic_bundle(
        health_summary=health_summary,
        receipt_summaries=receipt_summaries,
        strict=False,
    )
    serialized = json.dumps(bundle, ensure_ascii=False)

    assert "<REDACTED>" in serialized, serialized
    for leaked in (sk_token, ghp_token, "user:pass@", "SECRET123", cred_url):
        assert leaked not in serialized, f"secret substring leaked: {leaked}"

    redaction = bundle["redaction_summary"]
    assert redaction["secrets_redacted"] > 0, redaction
    assert redaction["findings_count"] >= redaction["secrets_redacted"], redaction

    _expect_value_error(
        lambda: diagnostic_bundle.build_diagnostic_bundle(
            health_summary=health_summary,
            receipt_summaries=receipt_summaries,
            strict=True,
        ),
        "strict=True with secret patterns and URL credentials",
    )
    print("[ok] 3. secret patterns and URL credentials redacted or refused in strict mode")


@test
def test_host_local_paths_redacted() -> None:
    win_backslash = "D:\\Projects\\secret\\file.json"
    win_slash = "C:/Users/alice/private.env"
    posix_home = "/home/alice/secret/key"
    posix_users = "/Users/bob/data.db"

    bundle = diagnostic_bundle.build_diagnostic_bundle(
        health_summary={
            "status": "ok",
            "checks_passed": 2,
            "checks_failed": 0,
            "notes": [f"win1={win_backslash}", f"win2={win_slash}"],
        },
        gate_summary={
            "status": "pass",
            "blockers": [],
            "warnings": [],
            "notes": [f"posix1={posix_home}"],
        },
        receipt_summaries=[
            {
                "receipt_id": "rcpt-path",
                "platform": "wechat",
                "account": "x-superplay-future-intelligence",
                "action": "inspect",
                "status": "ok",
                "summary": f"db at {posix_users}",
                "timestamp": "2026-12-29T10:10:00Z",
            }
        ],
    )
    serialized = json.dumps(bundle, ensure_ascii=False)

    assert "<PRIVATE_ROOT>" in serialized, serialized
    for path_fragment in (
        "D:\\\\Projects\\\\secret\\\\file.json",
        win_backslash,
        win_slash,
        posix_home,
        posix_users,
    ):
        assert path_fragment not in serialized, f"host path leaked: {path_fragment}"

    redaction = bundle["redaction_summary"]
    assert redaction["paths_redacted"] > 0, redaction
    assert redaction["findings_count"] >= redaction["paths_redacted"], redaction
    print("[ok] 4. Windows and POSIX host-local paths redacted")


@test
def test_cost_and_latency_provenance_never_zero_when_missing() -> None:
    bundle = diagnostic_bundle.build_diagnostic_bundle(
        observations=[
            {
                "step": "asr",
                "cost_usd": 0.05,
                "cost_provenance": "measured",
                "latency_ms": 120,
                "latency_provenance": "measured",
            },
            {
                "step": "tts",
                "cost_usd": 0.02,
                "cost_provenance": "estimated",
                "latency_ms": None,
                "latency_provenance": "measured",
            },
            {
                "step": "render",
            },
        ]
    )

    obs = bundle["observations"]
    assert len(obs) == 3, obs

    assert obs[0]["step"] == "asr", obs[0]
    assert obs[0]["cost_usd"] == 0.05, obs[0]
    assert obs[0]["cost_provenance"] == "measured", obs[0]
    assert obs[0]["latency_ms"] == 120, obs[0]
    assert obs[0]["latency_provenance"] == "measured", obs[0]

    assert obs[1]["step"] == "tts", obs[1]
    assert obs[1]["cost_usd"] == 0.02, obs[1]
    assert obs[1]["cost_provenance"] == "estimated", obs[1]
    assert obs[1]["latency_ms"] is None, obs[1]
    assert obs[1]["latency_provenance"] == "unknown", obs[1]

    assert obs[2]["step"] == "render", obs[2]
    assert obs[2]["cost_usd"] is None, obs[2]
    assert obs[2]["cost_provenance"] == "unknown", obs[2]
    assert obs[2]["latency_ms"] is None, obs[2]
    assert obs[2]["latency_provenance"] == "unknown", obs[2]

    summary = bundle["observations_summary"]
    assert summary["total_steps"] == 3, summary
    assert summary["measured_cost_steps"] == 1, summary
    assert summary["estimated_cost_steps"] == 1, summary
    assert summary["unknown_cost_steps"] == 1, summary
    assert summary["measured_cost_usd"] == 0.05, summary
    assert summary["measured_latency_steps"] == 1, summary
    assert summary["estimated_latency_steps"] == 0, summary
    assert summary["unknown_latency_steps"] == 2, summary
    assert summary["measured_latency_ms"] == 120, summary
    print("[ok] 5. cost/latency provenance keeps missing values unknown and totals measured-only")


@test
def test_all_missing_cost_keeps_totals_none() -> None:
    bundle = diagnostic_bundle.build_diagnostic_bundle(
        observations=[
            {
                "step": "plan",
                "cost_usd": 0.01,
                "cost_provenance": "estimated",
                "latency_ms": 50,
                "latency_provenance": "estimated",
            },
            {
                "step": "review",
            },
        ]
    )

    summary = bundle["observations_summary"]
    assert summary["total_steps"] == 2, summary
    assert summary["measured_cost_steps"] == 0, summary
    assert summary["measured_cost_usd"] is None, summary
    assert summary["measured_latency_steps"] == 0, summary
    assert summary["measured_latency_ms"] is None, summary
    print("[ok] 6. all-missing measured cost/latency keeps totals None")


@test
def test_negative_or_bool_metrics_rejected() -> None:
    cases = [
        ("cost_usd=True", {"step": "s1", "cost_usd": True, "cost_provenance": "measured"}),
        ("cost_usd=False", {"step": "s2", "cost_usd": False, "cost_provenance": "measured"}),
        ("cost_usd=-0.01", {"step": "s3", "cost_usd": -0.01, "cost_provenance": "measured"}),
        ("latency_ms=True", {"step": "s4", "latency_ms": True, "latency_provenance": "measured"}),
        ("latency_ms=-5", {"step": "s5", "latency_ms": -5, "latency_provenance": "measured"}),
    ]
    for label, row in cases:
        _expect_value_error(
            lambda r=row: diagnostic_bundle.build_diagnostic_bundle(observations=[r]),
            label,
        )
    print("[ok] 7. negative and boolean cost/latency metrics rejected")


@test
def test_inputs_not_mutated_and_format_bundle() -> None:
    sk_token = "sk-" + "C" * 24
    health_summary = {
        "status": "ok",
        "checks_passed": 2,
        "checks_failed": 0,
        "notes": [f"redacted {sk_token}"],
        "api_key": "SHOULD_DROP",
    }
    gate_summary = {
        "status": "pass",
        "blockers": [],
        "warnings": [],
        "notes": ["gate checked"],
    }
    receipt_summaries = [
        {
            "receipt_id": "rcpt-fmt",
            "platform": "wechat",
            "account": "x-superplay-1024",
            "action": "dry_run",
            "status": "ok",
            "summary": "path /home/alice/secret/key",
            "timestamp": "2026-12-29T10:15:00Z",
        }
    ]
    observations = [
        {
            "step": "asr",
            "cost_usd": 0.05,
            "cost_provenance": "measured",
            "latency_ms": 120,
            "latency_provenance": "measured",
        },
        {
            "step": "render",
        },
    ]

    before_health = copy.deepcopy(health_summary)
    before_gates = copy.deepcopy(gate_summary)
    before_receipts = copy.deepcopy(receipt_summaries)
    before_obs = copy.deepcopy(observations)

    bundle = diagnostic_bundle.build_diagnostic_bundle(
        health_summary=health_summary,
        gate_summary=gate_summary,
        receipt_summaries=receipt_summaries,
        observations=observations,
    )

    assert health_summary == before_health, "health_summary mutated"
    assert gate_summary == before_gates, "gate_summary mutated"
    assert receipt_summaries == before_receipts, "receipt_summaries mutated"
    assert observations == before_obs, "observations mutated"

    rendered = diagnostic_bundle.format_bundle(bundle)
    assert isinstance(rendered, str) and rendered.strip(), rendered
    assert "contentops.diagnostic-bundle/v1" in rendered, rendered
    assert "local_dry_run" in rendered, rendered
    assert "measured" in rendered, rendered
    assert "unknown" in rendered, rendered
    lowered = rendered.lower()
    assert "redaction_summary" in lowered or "redacted" in lowered, rendered
    print("[ok] 8. inputs unmutated and format_bundle renders expected fields")


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "diagnostic bundle")


if __name__ == "__main__":
    sys.exit(main())
