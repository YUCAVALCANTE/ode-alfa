"""Conservative static scanner for Python code that can destroy CPF/CNPJ values.

The code is parsed with :mod:`ast` and never imported or executed. A finding needs both a
destructive operation (numeric cast, non-digit stripping regex, ``zfill``...) and an operand that
*looks like* an identifier: a name, attribute, column key or keyword containing ``cpf`` or
``cnpj`` (high confidence) or a weaker hint such as ``documento`` (review). Names are hints, not
proof of semantics; the scanner never edits code and never reports source text.

Rules: ODE001 numeric cast · ODE002 ``re.sub`` stripping non-digits · ODE003 integer dtype /
``astype`` · ODE004 ``.str.replace`` stripping non-digits · ODE005 ``zfill``/zero padding.
Suppress a line with ``# ode-alfa: ignore`` or ``# ode-alfa: ignore[ODE001]``.
"""

from __future__ import annotations

import ast
import fnmatch
import os
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ..errors import ConfigurationError

Confidence = Literal["high", "review"]

RULES: dict[str, str] = {
    "ODE001": "Numeric cast of an identifier. Keep CPF/CNPJ as text; fix the source schema.",
    "ODE002": "Regex removes every non-digit: CNPJ letters are data. Remove only . / - after "
    "checking the format (ode_alfa.cnpj.normalize).",
    "ODE003": "Integer/float dtype for an identifier column. Read and store it as string.",
    "ODE004": "str.replace removes every non-digit: CNPJ letters are data. Remove only the mask.",
    "ODE005": "Zero padding rebuilds lost zeros without an authoritative source. Reject and "
    "investigate instead.",
}

DEFAULT_EXCLUDES = (
    ".git",
    ".hg",
    ".venv",
    "venv",
    "env",
    "build",
    "dist",
    "__pycache__",
    "node_modules",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "site-packages",
)
DEFAULT_MAX_BYTES = 2_000_000

_STRONG = re.compile(r"cpf|cnpj", re.I)
_WEAK = re.compile(r"documento|(^|_)doc($|_)|inscri[cç][aã]o|identificador|tax_?id", re.I)
_NONDIGIT = re.compile(r"^(\\D\+?|\[\^0-9\]\+?|\[\^\\d\]\+?)$")
_NUMERIC_DTYPES = {"int", "float", "int8", "int16", "int32", "int64", "uint64", "float64", "Int64"}
_IGNORE = re.compile(r"#\s*ode-alfa:\s*ignore(?:\[([A-Z0-9, ]+)\])?")


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    path: str
    line: int
    column: int
    confidence: Confidence
    recommendation: str


@dataclass(frozen=True, slots=True)
class SkippedFile:
    path: str
    reason: Literal["SYNTAX_ERROR", "UNREADABLE", "TOO_LARGE", "SYMLINK"]


@dataclass(slots=True)
class ScanReport:
    files_scanned: int = 0
    findings: list[Finding] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """``False`` when some file could not be analysed: absence of findings is not approval."""
        return not self.skipped


def _hint(text: str | None) -> Confidence | None:
    if not text:
        return None
    if _STRONG.search(text):
        return "high"
    if _WEAK.search(text):
        return "review"
    return None


def _operand_hint(node: ast.AST) -> Confidence | None:
    """Confidence that ``node`` holds an identifier, from names and constant keys."""
    best: Confidence | None = None
    for sub in ast.walk(node):
        text = None
        if isinstance(sub, ast.Name):
            text = sub.id
        elif isinstance(sub, ast.Attribute):
            text = sub.attr
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str) and len(sub.value) < 64:
            text = sub.value
        h = _hint(text)
        if h == "high":
            return h
        best = best or h
    return best


def _single_char(node: ast.AST) -> bool:
    """``x[i]`` with a non-slice, non-string index (one character of a string)."""
    if not isinstance(node, ast.Subscript) or isinstance(node.slice, ast.Slice):
        return False
    s = node.slice
    return not (isinstance(s, ast.Constant) and isinstance(s.value, str))


def _mentions_cnpj(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        text = sub.id if isinstance(sub, ast.Name) else getattr(sub, "attr", None)
        if isinstance(text, str) and "cnpj" in text.lower():
            return True
    return False


def _dtype_is_numeric(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id in _NUMERIC_DTYPES
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value in _NUMERIC_DTYPES
    if isinstance(node, ast.Attribute):  # np.int64, pd.Int64Dtype
        return node.attr in _NUMERIC_DTYPES or node.attr.startswith(("int", "Int", "float"))
    if isinstance(node, ast.Call):
        return _dtype_is_numeric(node.func)
    return False


def _is_nondigit_pattern(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and bool(_NONDIGIT.match(node.value))
    )


def _empty_string(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value == ""


def _func_name(call: ast.Call) -> str:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ""


class _Visitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.hits: list[tuple[str, int, int, Confidence]] = []

    def _add(self, rule: str, node: ast.AST, conf: Confidence | None) -> None:
        if conf is not None:
            self.hits.append(
                (rule, getattr(node, "lineno", 0), getattr(node, "col_offset", 0), conf)
            )

    def visit_Call(self, node: ast.Call) -> None:
        name = _func_name(node)
        args = node.args
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        receiver = node.func.value if isinstance(node.func, ast.Attribute) else None

        if name in {"int", "float", "to_numeric", "Decimal"} and args:
            arg = args[0]
            if _single_char(arg):
                # int(doc[i]) converts one digit while computing a check digit: fine for CPF,
                # a real bug for CNPJ (letters raise ValueError since 2026).
                if _mentions_cnpj(arg):
                    self._add("ODE001", node, "high")
            else:
                self._add("ODE001", node, _operand_hint(arg))
        elif name == "sub" and len(args) >= 3 and _is_nondigit_pattern(args[0]):
            if _empty_string(args[1]):
                self._add("ODE002", node, _operand_hint(args[2]))
        elif name == "astype" and receiver is not None and args:
            target = args[0]
            if isinstance(target, ast.Dict):
                for k, v in zip(target.keys, target.values, strict=True):
                    if k is not None and _dtype_is_numeric(v):
                        self._add("ODE003", node, _operand_hint(k))
            elif _dtype_is_numeric(target):
                self._add("ODE003", node, _operand_hint(receiver))
        elif name == "replace" and receiver is not None and len(args) >= 2:
            is_str_accessor = isinstance(receiver, ast.Attribute) and receiver.attr == "str"
            if is_str_accessor and _is_nondigit_pattern(args[0]) and _empty_string(args[1]):
                self._add("ODE004", node, _operand_hint(receiver))
        elif name == "zfill" and receiver is not None:
            self._add("ODE005", node, _operand_hint(receiver))
        elif name == "pad" and receiver is not None:
            fill = kw.get("fillchar")
            if isinstance(fill, ast.Constant) and fill.value == "0":
                self._add("ODE005", node, _operand_hint(receiver))

        dtype = kw.get("dtype")
        if isinstance(dtype, ast.Dict):  # read_csv(..., dtype={"CNPJ": int})
            for k, v in zip(dtype.keys, dtype.values, strict=True):
                if k is not None and _dtype_is_numeric(v):
                    self._add("ODE003", node, _operand_hint(k))
        self.generic_visit(node)


def scan_source(source: str, path: str = "<string>") -> list[Finding]:
    """Scan one module's source. Raises ``SyntaxError`` for invalid Python."""
    tree = ast.parse(source, filename=path)
    v = _Visitor()
    v.visit(tree)
    lines = source.splitlines()
    out: list[Finding] = []
    for rule, line, col, conf in sorted(set(v.hits), key=lambda h: (h[1], h[2], h[0])):
        text = lines[line - 1] if 0 < line <= len(lines) else ""
        m = _IGNORE.search(text)
        if m and (m.group(1) is None or rule in {r.strip() for r in m.group(1).split(",")}):
            continue
        out.append(Finding(rule, path, line, col + 1, conf, RULES[rule]))
    return out


def _iter_files(root: Path, excludes: Sequence[str]) -> Iterator[Path]:
    if root.is_file():
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if not any(fnmatch.fnmatch(d, pat) for pat in excludes)
        )
        for name in sorted(filenames):
            if name.endswith(".py"):
                yield Path(dirpath) / name


def scan_path(
    root: str | os.PathLike[str],
    *,
    exclude: Iterable[str] = (),
    ignore_rules: Iterable[str] = (),
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> ScanReport:
    """Scan ``.py`` files under ``root`` (a directory or a single file)."""
    base = Path(root)
    if not base.exists():
        raise ConfigurationError("path does not exist")
    ignored = set(ignore_rules)
    unknown = ignored - RULES.keys()
    if unknown:
        raise ConfigurationError(f"unknown rule(s): {sorted(unknown)}")
    excludes = (*DEFAULT_EXCLUDES, *exclude)
    report = ScanReport()
    anchor = base if base.is_dir() else base.parent
    for f in _iter_files(base, excludes):
        rel = f.relative_to(anchor).as_posix()
        if any(fnmatch.fnmatch(rel, pat) for pat in exclude):
            continue
        if f.is_symlink():
            report.skipped.append(SkippedFile(rel, "SYMLINK"))
            continue
        try:
            if f.stat().st_size > max_bytes:
                report.skipped.append(SkippedFile(rel, "TOO_LARGE"))
                continue
            source = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            report.skipped.append(SkippedFile(rel, "UNREADABLE"))
            continue
        try:
            found = scan_source(source, rel)
        except (SyntaxError, ValueError):
            report.skipped.append(SkippedFile(rel, "SYNTAX_ERROR"))
            continue
        report.files_scanned += 1
        report.findings.extend(x for x in found if x.rule_id not in ignored)
    return report


def report_to_dict(report: ScanReport) -> dict[str, object]:
    """Plain, deterministic dict for JSON output (no source text, no values)."""
    from .. import __version__

    return {
        "schema_version": "1",
        "package_version": __version__,
        "complete": report.complete,
        "files_scanned": report.files_scanned,
        "files_skipped": [{"path": s.path, "reason": s.reason} for s in report.skipped],
        "findings": [
            {
                "rule_id": x.rule_id,
                "path": x.path,
                "line": x.line,
                "column": x.column,
                "confidence": x.confidence,
                "recommendation": x.recommendation,
            }
            for x in report.findings
        ],
    }
