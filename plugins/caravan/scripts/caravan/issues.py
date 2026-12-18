"""Findings reported by the engine: errors stop a document, warnings are shown to the user."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional


@dataclass
class Issue:
    code: str
    severity: str  # "error" or "warning"
    message: str  # English
    line: Optional[int] = None


def errors(issues: Iterable[Issue]) -> List[Issue]:
    return [i for i in issues if i.severity == "error"]
