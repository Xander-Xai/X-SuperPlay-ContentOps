#!/usr/bin/env python3
"""Run one approved image task through the MiniMax M Plan provider.

This entry used to generate an image from a bare ``--prompt``. That made it a
second door around the per-task provider choice: anyone could spend quota without
recording who chose MiniMax or why. It is now the same door as every other
production entry — :mod:`contentops.media.image_execution` — with the MiniMax
provider as the thing behind it.

What it will do
---------------
- run ``--task`` only when that task carries a valid, unexpired provider choice;
- keep the provider's own billing guard, cache reuse and one-attempt rule;
- write a durable attempt record and advance the round/image budget;
- refuse when another process holds the task, or when the last attempt ended in
  an unknown outcome.

What it will not do
-------------------
- generate without ``--project`` and ``--task``;
- print a credential, a credential fragment or an Authorization header;
- mark anything ``production_ready``: a generated image always awaits human review;
- let a generated image be registered as evidence;
- guess the container from a file extension.

Usage
-----
```
python scripts/generate_image.py --health
python scripts/generate_image.py --project projects/x-growth-en --task cover-01
```
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import image_execution, image_provider_route as route  # noqa: E402
from contentops.media.contract import BillingBlocked, CapabilityNotSupported  # noqa: E402
from contentops.media.credentials import CredentialBindingError  # noqa: E402
from contentops.media.image_fingerprint import DimensionRejected  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", help="project directory that owns the task")
    parser.add_argument("--task", help="image task id under <project>/image-tasks/")
    # The diagnostic flags stay so a bad canvas can be refused locally, with a
    # machine-readable verdict, before any provider is considered. They never
    # authorise a generation on their own.
    parser.add_argument("--prompt", default="", help="diagnostic only; never authorises a call")
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--out-dir", default=None,
                        help="where the provider writes its working files")
    parser.add_argument(
        "--health", action="store_true",
        help="report provider availability only; generates nothing")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _blocked(status: str, reasons, code: int = 1) -> int:
    print(json.dumps({"status": status, "reasons": list(reasons), "generated": False},
                     indent=2, ensure_ascii=False))
    return code


def _health_payload() -> dict:
    from pathlib import Path as _Path

    from contentops.media.minimax_image import MiniMaxMPlanImageProvider

    capabilities = route.probe(credential_resolver=route.official_credential_resolver)
    # ``capabilities()`` reports configured limits, not a live provider. Building
    # the object with no guard keeps health from needing a credential just to say
    # that a generated image is not evidence; nothing here calls a provider.
    provider_capabilities = MiniMaxMPlanImageProvider(
        guard=None, work_dir=_Path("."), cli=None).capabilities()
    return {
        "health": {"minimax": capabilities[route.MINIMAX]},
        "capabilities": {**provider_capabilities, "gate": capabilities},
        "generated": False,
    }


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.health:
        print(json.dumps(_health_payload(), indent=2, ensure_ascii=False))
        return 0

    if args.width and args.height:
        from contentops.media.image_fingerprint import validate_dimensions

        try:
            validate_dimensions(args.width, args.height)
        except DimensionRejected as exc:
            print(json.dumps({
                "status": "BLOCKED",
                "verdict": "DIMENSIONS_REJECTED_LOCALLY",
                "reasons": [str(exc)],
                "generated": False,
                "provider_call": False,
            }, indent=2, ensure_ascii=False))
            return 2

    if not args.project or not args.task:
        return _blocked("BLOCKED", [
            "generation needs --project and --task: the provider choice is recorded "
            "per task, and a bare prompt has no owner answer behind it",
        ], 2)

    try:
        result = image_execution.execute_task(
            Path(args.project), args.task,
            out_dir=Path(args.out_dir) if args.out_dir else None,
        )
    except route.ProviderSelectionRequired as exc:
        return _blocked("BLOCKED", [str(exc)], 1)
    except route.ProviderUnavailable as exc:
        return _blocked("BLOCKED", [str(exc)], 1)
    except image_execution.ExecutionBusy as exc:
        return _blocked("BUSY", [str(exc)], 1)
    except route.TaskFormatError as exc:
        return _blocked("BLOCKED", [str(exc)], 2)
    except CredentialBindingError as exc:
        return _blocked("BLOCKED", [f"CREDENTIAL_NOT_BOUND_TO_TRANSPORT: {exc}"], 7)
    except BillingBlocked as exc:
        return _blocked("BLOCKED", [f"{exc.verdict}: {'; '.join(exc.reasons)}"], 7)
    except CapabilityNotSupported as exc:
        return _blocked("BLOCKED", [str(exc)], 1)
    except DimensionRejected as exc:
        return _blocked("BLOCKED", [f"DIMENSIONS_REJECTED_LOCALLY: {exc}"], 2)
    except RuntimeError as exc:
        return _blocked("FAILED", [str(exc)], 1)

    payload = dict(result)
    payload["provider_kind"] = "provider_call"
    payload["production_ready"] = False
    payload["human_review"] = "PENDING_FOUNDER_REVIEW"
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
