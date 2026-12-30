"""SARIF 2.1.0 output of the scanner, for GitHub code scanning and other viewers."""

from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import quote

from .scanner import RULES, ScanReport

_DOCS = "https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/auditoria.md"


def to_sarif(report: ScanReport, *, prefix: str = "") -> dict[str, object]:
    """Convert a report. ``prefix`` is the scanned folder relative to the repository root."""
    from .. import __version__

    def uri(path: str) -> str:
        return quote(str(PurePosixPath(prefix) / path))

    ids = list(RULES)
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "ode-alfa",
                        "version": __version__,
                        "informationUri": "https://github.com/YUCAVALCANTE/ode-alfa",
                        "rules": [
                            {
                                "id": rule,
                                "shortDescription": {"text": text.split(". ")[0].split(": ")[0]},
                                "fullDescription": {"text": text},
                                "helpUri": _DOCS,
                            }
                            for rule, text in RULES.items()
                        ],
                    }
                },
                "invocations": [
                    {
                        "executionSuccessful": report.complete,
                        "toolExecutionNotifications": [
                            {
                                "level": "error",
                                "message": {"text": f"File not analysed: {s.reason}"},
                                "locations": [
                                    {"physicalLocation": {"artifactLocation": {"uri": uri(s.path)}}}
                                ],
                            }
                            for s in report.skipped
                        ],
                    }
                ],
                "results": [
                    {
                        "ruleId": f.rule_id,
                        "ruleIndex": ids.index(f.rule_id),
                        "level": "warning" if f.confidence == "high" else "note",
                        "message": {"text": f.recommendation},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": uri(f.path)},
                                    "region": {"startLine": f.line, "startColumn": f.column},
                                }
                            }
                        ],
                    }
                    for f in report.findings
                ],
            }
        ],
    }
