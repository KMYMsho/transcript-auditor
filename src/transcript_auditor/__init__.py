"""Deterministic dialogue transcript auditor for human and AI conversations."""
from __future__ import annotations

from transcript_auditor.auditor import (
    AuditMode,
    AuditReport,
    DialogueMetrics,
    EvidenceFlag,
    GateResult,
    GateStatus,
    Speaker,
    Turn,
    audit_transcript,
    main,
    parse_transcript,
    render_markdown_audit,
    render_semantic_prompt,
)

__all__ = [
    "AuditMode",
    "AuditReport",
    "DialogueMetrics",
    "EvidenceFlag",
    "GateResult",
    "GateStatus",
    "Speaker",
    "Turn",
    "audit_transcript",
    "main",
    "parse_transcript",
    "render_markdown_audit",
    "render_semantic_prompt",
    "__version__",
]
__version__ = "0.1.0"
