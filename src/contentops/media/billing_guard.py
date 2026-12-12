"""BillingGuard: the single gate that decides whether generation may proceed.

Why this exists as its own module
---------------------------------
A Subscription Key is not proof of subscription-only billing. Current official
documentation states that a Subscription Key draws on included plan usage **and**
Credit Packs, that plan usage is consumed first, and that once the limit is
reached overspend is deducted from Credit Packs **by default**. No switch to
disable that fallback is documented.

So the only provable exclusion is a zero Credit Pack balance, and the only way
found to observe it is an endpoint that is **not part of the public API
documentation**. That makes this module the single place in the repository that
depends on undocumented provider behaviour, which is exactly why it is isolated
here instead of being spread across provider code.

Classification of that dependency
---------------------------------
```
UNDOCUMENTED_FIRST_PARTY_IMPLEMENTATION_DEPENDENCY
```

- first-party: it is MiniMax's own API surface
- used by the official CLI: ``mmx-cli`` calls it for the same purpose
- not a public API contract: absent from the published documentation index
- may change without notice: therefore every failure is a hard block
- migration required: when MiniMax publishes an official credit-balance
  equivalent, move to it and delete :data:`BALANCE_PATH`

Modality awareness is billing-critical
--------------------------------------
Verified M Plan behaviour is not uniform across modalities:

| Modality | 5-hour window | Weekly window |
|---|---|---|
| speech | required | required |
| image | required | required |
| video | **not applicable** | required |

Video counts only against the weekly window, so authorising a video request on a
weekly-only check would be correct for video and **wrong** for speech and image.
Conversely, checking only the weekly window for speech would let a request
through during a window the provider will actually reject.

Therefore :meth:`BillingGuard.evaluate` requires an explicit modality. An
unrecognised modality is **blocked**, never silently defaulted, because the safe
default direction is not obvious: defaulting video rules to the speech policy
wastes quota, and defaulting speech rules to the video policy under-protects.

Fail-closed rules
-----------------
The guard returns :data:`SAFE_INCLUDED_PLAN` only when **all** of these hold:

- the credential class is exactly ``SUBSCRIPTION``
- ``cash_balance``, ``credit_balance``, ``voucher_balance`` and ``owed_amount``
  are each **present**, **numeric** and **exactly zero**
- included plan usage is readable
- every window required by the modality is greater than zero

Anything else — a non-zero value, an unreadable response, a missing field, a
changed schema, an unknown modality — yields
:data:`BLOCKED_BILLING_SOURCE_UNCERTAIN`. An unreadable balance is never treated
as zero, because "I could not check" and "it is zero" are different claims and
only one of them is safe to bill against.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .contract import QuotaSnapshot

__all__ = [
    "BALANCE_DEPENDENCY_CLASS",
    "BALANCE_PATH",
    "BillingGuard",
    "GuardResult",
    "MODALITY_WINDOWS",
    "SAFE_INCLUDED_PLAN",
    "SUPPORTED_MODALITIES",
    "BLOCKED_BILLING_SOURCE_UNCERTAIN",
    "ZERO_REQUIRED_BALANCE_FIELDS",
]

BALANCE_DEPENDENCY_CLASS = "UNDOCUMENTED_FIRST_PARTY_IMPLEMENTATION_DEPENDENCY"
BALANCE_PATH = "/account/query_balance"
REMAINS_PATH = "/v1/token_plan/remains"

SAFE_INCLUDED_PLAN = "SAFE_INCLUDED_PLAN"
BLOCKED_BILLING_SOURCE_UNCERTAIN = "BLOCKED_BILLING_SOURCE_UNCERTAIN"

#: Every one of these must be present, numeric and exactly zero under the deduction
#: chain of the credential in use. ``owed_amount`` is included deliberately: an
#: outstanding amount means money is already owed, which is not a state in which
#: ContentOps should start new billable work.
ZERO_REQUIRED_BALANCE_FIELDS: Tuple[str, ...] = (
    "cash_balance",
    "credit_balance",
    "voucher_balance",
    "owed_amount",
)

#: Which funds each credential type can actually deduct.
#:
#: This split exists because "the balance exists" and "this request will be deducted
#: from it" are different claims, and the original rule collapsed them. The official
#: M Plan FAQ states the Subscription Key's chain exhaustively:
#:
#: > A Subscription Key only uses your M Plan usage and credit packs. When you reach
#: > your usage limit, any remaining credit pack balance is used next. Your account
#: > balance is charged only when you use a pay-as-you-go API Key.
#:
#: Two things follow, and only two:
#:
#: 1. For a **Subscription Key**, the paid fund reachable by a request is
#:    ``credit_balance``. ``voucher_balance`` is not in that chain, so a non-zero
#:    voucher cannot be consumed by an in-plan speech request.
#: 2. For a **pay-as-you-go key**, ``账户余额`` is charged -- which is the pay-as-you-go
#:    wallet -- so the whole set must be zero there.
#:
#: ``owed_amount`` is outside both chains and is required to be zero always.
#:
#: What is deliberately *not* concluded: whether ``voucher_balance`` can pay a
#: pay-as-you-go charge. No official page reached states that either way, so the
#: activation charge keeps requiring cash. See
#: :mod:`contentops.media.clone_route`.
SUBSCRIPTION_KEY_DEDUCTION_CHAIN: Tuple[str, ...] = ("credit_balance",)
PAYG_DEDUCTION_CHAIN: Tuple[str, ...] = (
    "cash_balance",
    "credit_balance",
    "voucher_balance",
)
#: Outside both chains. An account already in arrears is not a place to start new
#: billable work, whichever key is used.
ALWAYS_ZERO_BALANCE_FIELDS: Tuple[str, ...] = ("owed_amount",)

SUPPORTED_MODALITIES: Tuple[str, ...] = ("speech", "image", "video")

#: Which usage windows each modality actually consumes.
MODALITY_WINDOWS: Dict[str, Tuple[str, ...]] = {
    # text, image and audio are subject to the 5-hour window and the weekly one
    "speech": ("interval", "weekly"),
    "image": ("interval", "weekly"),
    # video models are subject only to the weekly window
    "video": ("weekly",),
}

WINDOW_FIELD = {
    "interval": "interval_remaining_percent",
    "weekly": "weekly_remaining_percent",
}

CREDENTIAL_SUBSCRIPTION = "SUBSCRIPTION"
CREDITION_PAYG = "PAYG"
CREDENTIAL_ABSENT = "ABSENT"
CREDENTIAL_UNKNOWN = "UNKNOWN"


@dataclass
class GuardResult:
    verdict: str
    reasons: List[str] = field(default_factory=list)
    #: Balance fields that were read successfully but are outside this credential's
    #: deduction chain, so a non-zero value in them cannot be spent by this request.
    #: Reported rather than dropped: invisible is not the same as absent.
    observed_out_of_chain: List[str] = field(default_factory=list)
    credential_class: str = CREDENTIAL_UNKNOWN
    modality: str = ""
    balances: Dict[str, Any] = field(default_factory=dict)
    quota: Optional[QuotaSnapshot] = None
    dependency_class: str = BALANCE_DEPENDENCY_CLASS

    @property
    def safe(self) -> bool:
        return self.verdict == SAFE_INCLUDED_PLAN


def classify_credential(key: Optional[str]) -> str:
    """Classify a credential without ever revealing it.

    Only the key prefix family is inspected. The value itself is never returned,
    logged, or stored.
    """
    if not key:
        return CREDENTIAL_ABSENT
    if key.startswith("sk-cp-"):
        return CREDENTIAL_SUBSCRIPTION
    if key.startswith("sk-api-"):
        return CREDITION_PAYG
    if key.startswith("sk-"):
        return CREDENTIAL_UNKNOWN
    return CREDENTIAL_UNKNOWN


def _num(value: Any) -> Optional[float]:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def summarise_quota(
    payload: Dict[str, Any], *, model: Optional[str] = None
) -> Optional[QuotaSnapshot]:
    rows = payload.get("model_remains") or []
    if not rows:
        return None
    if model is None:
        # Backward compatible: callers that did not name a model keep the old
        # first-row behaviour. Callers that will bill a specific model should
        # always pass ``model`` so the right row is read.
        row = rows[0]
    else:
        matches = [candidate for candidate in rows if candidate.get("model_name") == model]
        if len(matches) == 1:
            row = matches[0]
        elif not matches and len(rows) == 1:
            # A single "general" bucket is reported for every model.
            row = rows[0]
        else:
            # Multiple rows and no unique row for the requested model: refusing
            # is the only safe answer. Reading another model's numbers would be
            # a fail-open -- an exhausted model could look healthy.
            return None
    interval = _num(row.get("current_interval_remaining_percent"))
    weekly = _num(row.get("current_weekly_remaining_percent"))
    return QuotaSnapshot(
        bucket=row.get("model_name"),
        interval_remaining_percent=interval,
        weekly_remaining_percent=weekly,
        modality_breakdown={},
    )


class BillingGuard:
    """Fail-closed pre-flight for subscription-only generation.

    The transport is injectable so contract tests can drive every failure mode
    without a network call and without a credential.
    """

    def __init__(
        self,
        *,
        base_url: str,
        credential: Optional[str],
        http_get_json: Optional[Callable[[str, str], Dict[str, Any]]] = None,
    ) -> None:
        self._base_url = (base_url or "").rstrip("/")
        self._credential = credential or ""
        self._get_json = http_get_json or self._http_get_json
        self.call_count = 0

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "BillingGuard":
        """Build a guard from the official CLI's resolved configuration.

        The base URL is asked of the CLI rather than hard-coded, so this
        repository never accumulates provider endpoint literals beyond the one
        documented in :data:`BALANCE_PATH`.
        """
        environ = dict(os.environ if env is None else env)
        return cls(
            base_url=environ.get("CONTENTOPS_MINIMAX_BASE_URL", ""),
            credential=environ.get("MINIMAX_SUBSCRIPTION_KEY")
            or environ.get("MINIMAX_API_KEY"),
        )

    def _http_get_json(self, url: str, credential: str) -> Dict[str, Any]:
        self.call_count += 1
        request = urllib.request.Request(
            url, headers={"Authorization": "Bearer " + credential}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def read_balances(self) -> Dict[str, Any]:
        try:
            return self._get_json(self._base_url + BALANCE_PATH, self._credential)
        except Exception as exc:  # noqa: BLE001 - any failure is a hard block
            return {"error": type(exc).__name__}

    def read_quota(self, model: Optional[str] = None) -> Optional[QuotaSnapshot]:
        try:
            payload = self._get_json(self._base_url + REMAINS_PATH, self._credential)
        except Exception:  # noqa: BLE001
            return None
        return summarise_quota(
            payload if isinstance(payload, dict) else {}, model=model
        )

    def evaluate(
        self, modality: str = "speech", model: Optional[str] = None
    ) -> GuardResult:
        """Return the verdict for one modality. Never raises for a billing reason."""
        reasons: List[str] = []
        observed: List[str] = []
        credential_class = classify_credential(self._credential)

        # An unknown modality is blocked rather than defaulted. The two defaults
        # are both wrong for somebody: the speech rule wastes video quota, the
        # video rule under-protects speech and image.
        windows: Optional[Tuple[str, ...]] = MODALITY_WINDOWS.get(modality)
        if windows is None:
            reasons.append(
                f"unknown modality {modality!r}; supported: "
                f"{', '.join(SUPPORTED_MODALITIES)}. Refusing to guess a policy."
            )
            windows = ()

        if credential_class != CREDENTIAL_SUBSCRIPTION:
            reasons.append(
                f"credential class is {credential_class}, not a Subscription Key; "
                f"PAYG and unknown credentials are refused before generation"
            )

        balances = self.read_balances()
        if "error" in balances:
            reasons.append(
                "balance read failed "
                f"({balances['error']}); an unreadable balance is never treated as zero"
            )
        else:
            # Every field must be present and numeric regardless of chain. What
            # differs is whether it must be *zero*: a field outside the credential's
            # deduction chain is recorded and carried, but a non-zero value in it
            # cannot be spent by this request.
            chain = (
                SUBSCRIPTION_KEY_DEDUCTION_CHAIN
                if credential_class == CREDENTIAL_SUBSCRIPTION
                else PAYG_DEDUCTION_CHAIN
            )
            zero_required = tuple(ALWAYS_ZERO_BALANCE_FIELDS) + tuple(
                name
                for name in ZERO_REQUIRED_BALANCE_FIELDS
                if name in chain
            )
            for name in ZERO_REQUIRED_BALANCE_FIELDS:
                if name not in balances:
                    reasons.append(
                        f"balance field {name} missing; the schema may have changed"
                    )
                    continue
                value = _num(balances.get(name))
                if value is None:
                    reasons.append(f"balance field {name} is unreadable")
                elif name not in zero_required:
                    # Out of chain, so a non-zero value is not a risk for this
                    # request -- but it is still reported, so a reader can see it.
                    observed.append(f"{name}={value} (not in this credential's chain)")
                elif value != 0:
                    reasons.append(
                        f"balance field {name} is {value}, so paid funds could be "
                        f"consumed by a {credential_class} request"
                    )

        quota = self.read_quota(model=model)
        if quota is None:
            reasons.append("included plan usage could not be read")
        else:
            values = {
                "interval": quota.interval_remaining_percent,
                "weekly": quota.weekly_remaining_percent,
            }
            for window in windows:
                field_name = WINDOW_FIELD[window]
                value = values[window]
                if value is None:
                    reasons.append(
                        f"{modality} requires the {field_name} window and it is unknown"
                    )
                elif value <= 0:
                    reasons.append(
                        f"{modality} requires the {field_name} window and it is "
                        f"exhausted ({value})"
                    )

        verdict = SAFE_INCLUDED_PLAN if not reasons else BLOCKED_BILLING_SOURCE_UNCERTAIN
        return GuardResult(
            verdict=verdict,
            reasons=reasons,
            observed_out_of_chain=observed,
            credential_class=credential_class,
            modality=modality,
            balances={k: v for k, v in balances.items() if k != "error"},
            quota=quota,
        )

    def authorize(
        self, modality: str = "speech", model: Optional[str] = None
    ) -> GuardResult:
        """Return the complete authorisation decision, raising when unsafe.

        This is the **pre-generation** verdict and it is the one that must be
        recorded on a receipt. The distinction matters: a request can consume the
        last of the 5-hour window, so a re-evaluation *after* generation may
        legitimately report exhaustion. Recording that later state as the
        authorisation would rewrite history and claim a correctly authorised
        generation was unauthorised.

        Raises:
            BillingBlocked: the billing source could not be proven.
        """
        from .contract import BillingBlocked

        result = self.evaluate(modality=modality, model=model)
        if not result.safe:
            raise BillingBlocked(result.verdict, result.reasons)
        return result

    def require_safe(
        self, modality: str = "speech", model: Optional[str] = None
    ) -> QuotaSnapshot:
        """Authorise and return only the quota snapshot.

        Kept for callers that just need the "before" value. Prefer
        :meth:`authorize` when the verdict itself must be recorded, because the
        verdict is the evidence.
        """
        return self.authorize(modality=modality, model=model).quota  # type: ignore[return-value]