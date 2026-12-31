"""Independent pre-publication compliance gate (Issue #550 / T8)."""

from .gate import (  # noqa: F401
    AI_LABEL_VALUES,
    CHECKLIST_REL,
    SCHEMA,
    STEPS,
    compliance_scope,
    evaluate,
    write_receipt,
)

__all__ = ["AI_LABEL_VALUES", "CHECKLIST_REL", "SCHEMA", "STEPS",
           "compliance_scope", "evaluate", "write_receipt"]
