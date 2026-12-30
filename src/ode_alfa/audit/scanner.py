"""Conservative static scanner for Python code (and, optionally, SQL) that can destroy CPF/CNPJ.

The code is parsed with :mod:`ast` and never imported or executed. A finding needs both a
destructive operation (numeric cast, non-digit stripping regex, ``zfill``...) and an operand that
*looks like* an identifier: a name, attribute, column key or keyword containing ``cpf`` or
``cnpj`` (high confidence) or a weaker hint such as ``documento`` (review). Names are hints, not
proof of semantics; the scanner never edits code and never reports source text.

Rules: ODE001 numeric cast · ODE002 stripping non-digits (``re.sub``, compiled patterns,
``isdigit`` filters) · ODE003 integer dtype / ``astype`` · ODE004 ``.str.replace`` stripping
non-digits · ODE005 ``zfill``/zero padding · ODE006 identifier passed to a function of the scanned
tree (or a lambda) that strips non-digits · ODE007 digits-only pattern or test on a CNPJ ·
ODE008 ``0001`` taken as proof that a CNPJ is the head office. Access keys of fiscal documents
(``chave_nfe``, ``chNFe``) embed a CNPJ and follow the same rules.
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
from ._modules import Index, Module, summarize

Confidence = Literal["high", "review"]

RULES: dict[str, str] = {
    "ODE001": "Numeric cast of an identifier. Keep CPF/CNPJ as text; fix the source schema.",
    "ODE002": "Removes every non-digit: CNPJ letters are data. Remove only . / - after "
    "checking the format (ode_alfa.cnpj.normalize).",
    "ODE003": "Integer/float dtype for an identifier column. Read and store it as string.",
    "ODE004": "str.replace removes every non-digit: CNPJ letters are data. Remove only the mask.",
    "ODE005": "Zero padding rebuilds lost zeros without an authoritative source. Reject and "
    "investigate instead.",
    "ODE006": "This function removes every non-digit: CNPJ letters are data. Use a function that "
    "removes only . / - (ode_alfa.cnpj.normalize).",
    "ODE007": "Digits-only pattern or test: it rejects or truncates a CNPJ with letters. Validate "
    "with ode_alfa.cnpj.validate (or ode_alfa.nfe_key for access keys).",
    "ODE008": "The order number 0001 does not prove that a CNPJ is the head office: a branch with "
    "another number can become one. Use the registry's own field.",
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

_KEY = r"ch_?(?:nf|nfc|ct|mdf)_?e(?![a-z])|chave_?(?:da_?|de_?|do_?)?(?:nf|nfc|ct|mdf)_?e(?![a-z])"
_ACCESS = r"chave_?(?:de_?)?acesso"
_STRONG = re.compile(rf"cpf|cnpj|{_KEY}", re.I)
_LETTERS = re.compile(rf"cnpj|{_KEY}|{_ACCESS}", re.I)  # documents that may contain letters
_WEAK = re.compile(
    _ACCESS + r"|documento|(^|_)doc($|_)|inscri[cç][aã]o|identificador|tax_?id", re.I
)
_NONDIGIT = re.compile(r"^(\\D\+?|\[\^0-9\]\+?|\[\^\\d\]\+?)$")
# \\d, \\d+, (\\d+), \\d{14}, or the numeric CNPJ mask, optionally anchored or grouped
_DIGITS_ONLY = re.compile(
    r"^\^?\(?(?:(?:\\d|\[0-9\])(?:\+|\{14\}|\{44\})?"
    r"|(?:(?:\\d|\[0-9\])\{\d\}(?:\\?[./-]\??)?){5})\)?(?:\$|\\Z)?$"
)
_DIGIT_TESTS = {"isdigit", "isdecimal", "isnumeric"}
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
    reason: Literal["SYNTAX_ERROR", "UNREADABLE", "TOO_LARGE", "SYMLINK", "UNSUPPORTED_SQL"]


@dataclass(slots=True)
class ScanReport:
    files_scanned: int = 0
    findings: list[Finding] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """``False`` when some file could not be analysed: absence of findings is not approval."""
        return not self.skipped


# Names that contain "documento" or "inscricao" but hold something else
_NOT_ID = re.compile(
    r"(^|_)(valor|vlr|vl|total|data|dt|tipo|tp|qtde?|quantidade|serie)_|municipal|estadual", re.I
)


def _carries_letters(text: str) -> bool:
    return bool(_LETTERS.search(text))


def _hint(text: str | None) -> Confidence | None:
    if not text:
        return None
    if _STRONG.search(text):
        return "high"
    if _WEAK.search(text) and not _NOT_ID.search(text):
        return "review"
    return None


def _letter_hint(node: ast.AST) -> Confidence | None:
    """Like ``_operand_hint``, but ``None`` for a CPF: it has no letters to lose."""
    hint = _operand_hint(node)
    return None if hint == "high" and not _names_cnpj(node) else hint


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
        if isinstance(text, str) and _carries_letters(text):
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


def _keeps_digits(test: ast.AST, var: str) -> bool:
    """``var.isdigit()``, ``var in "0123456789"`` or ``var in string.digits``."""
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute):
        f = test.func
        return f.attr in _DIGIT_TESTS and isinstance(f.value, ast.Name) and f.value.id == var
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.In):
        right = test.comparators[0]
        digits = (isinstance(right, ast.Constant) and right.value == "0123456789") or (
            isinstance(right, ast.Attribute) and right.attr == "digits"
        )
        return digits and isinstance(test.left, ast.Name) and test.left.id == var
    return False


def _compiled_nondigit(node: ast.AST | None) -> bool:
    return (
        isinstance(node, ast.Call)
        and _func_name(node) == "compile"
        and bool(node.args)
        and _is_nondigit_pattern(node.args[0])
    )


def _stripped_operand(call: ast.Call, compiled: set[str]) -> ast.AST | None:
    """The text from which ``call`` removes every non-digit, or ``None``."""
    name, args = _func_name(call), call.args
    receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
    if name == "sub" and len(args) >= 3 and _is_nondigit_pattern(args[0]):
        return args[2] if _empty_string(args[1]) else None
    if name == "sub" and len(args) >= 2 and _empty_string(args[0]):
        by_name = isinstance(receiver, ast.Name) and receiver.id in compiled
        return args[1] if by_name or _compiled_nondigit(receiver) else None
    if name == "join" and len(args) == 1 and isinstance(args[0], ast.GeneratorExp | ast.ListComp):
        gen = args[0].generators[0]
        if len(args[0].generators) == 1 and isinstance(gen.target, ast.Name):
            var = gen.target.id
            if any(_keeps_digits(t, var) for t in gen.ifs):
                return gen.iter
    if name == "filter" and receiver is None and len(args) == 2:
        fn = args[0]
        if isinstance(fn, ast.Attribute) and fn.attr in _DIGIT_TESTS:
            return args[1]
        if isinstance(fn, ast.Lambda) and len(fn.args.args) == 1:
            return args[1] if _keeps_digits(fn.body, fn.args.args[0].arg) else None
    return None


def _strips_a_parameter(
    fn: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, compiled: set[str]
) -> bool:
    """``fn`` strips non-digits from a parameter whose own name gives no hint.

    A parameter called ``cnpj`` is already reported at the operation itself.
    """
    params = {a.arg for a in (*fn.args.posonlyargs, *fn.args.args)}
    for sub in ast.walk(fn):
        operand = _stripped_operand(sub, compiled) if isinstance(sub, ast.Call) else None
        if operand is None or _operand_hint(operand):
            continue
        if any(isinstance(n, ast.Name) and n.id in params for n in ast.walk(operand)):
            return True
    return False


def _names_cnpj(node: ast.AST) -> bool:
    """Like ``_mentions_cnpj``, but also accepts column keys such as ``df["CNPJ"]``."""
    return _mentions_cnpj(node) or any(
        isinstance(s, ast.Constant)
        and isinstance(s.value, str)
        and len(s.value) < 64
        and _carries_letters(s.value)
        for s in ast.walk(node)
    )


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def _summary(tree: ast.Module, path: str) -> Module:
    compiled = _Visitor(tree).compiled

    def strips(fn: ast.AST) -> bool:
        assert isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef)
        return _strips_a_parameter(fn, compiled)

    return summarize(tree, path, strips)


class _Visitor(ast.NodeVisitor):
    def __init__(self, tree: ast.AST, imported: Iterable[str] = ()) -> None:
        # Names are resolved per module, without scopes. A name bound more than once to
        # different things is ambiguous and is left out.
        bound: dict[str, list[bool]] = {}
        for sub in ast.walk(tree):
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    if isinstance(t, ast.Name):
                        bound.setdefault(t.id, []).append(_compiled_nondigit(sub.value))
        self.compiled = {n for n, v in bound.items() if all(v)}
        defs: dict[str, list[bool]] = {}
        for sub in ast.walk(tree):
            if isinstance(sub, ast.FunctionDef | ast.AsyncFunctionDef):
                defs.setdefault(sub.name, []).append(_strips_a_parameter(sub, self.compiled))
        self.strippers = {n for n, v in defs.items() if all(v)}
        self.strippers |= {n for n in imported if n.split(".")[0] not in defs.keys() | bound.keys()}
        self.cpf_tests: set[ast.AST] = set()  # len(x) == 11 and x.isdigit()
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
                self._add("ODE004", node, _letter_hint(receiver))
        elif name == "zfill" and receiver is not None:
            self._add("ODE005", node, _operand_hint(receiver))
        elif name == "pad" and receiver is not None:
            fill = kw.get("fillchar")
            if isinstance(fill, ast.Constant) and fill.value == "0":
                self._add("ODE005", node, _operand_hint(receiver))

        stripped = _stripped_operand(node, self.compiled)
        if stripped is not None:
            self._add("ODE002", node, _letter_hint(stripped))
        self._check_wrapper(node, name, receiver)
        self._check_digits_only(node, name, receiver)

        dtype = kw.get("dtype")
        if isinstance(dtype, ast.Dict):  # read_csv(..., dtype={"CNPJ": int})
            for k, v in zip(dtype.keys, dtype.values, strict=True):
                if k is not None and _dtype_is_numeric(v):
                    self._add("ODE003", node, _operand_hint(k))
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """``len(doc) == 11 and doc.isdigit()`` is the CPF branch, where digits are right."""
        eleven = {
            ast.dump(v.left.args[0])
            for v in node.values
            if isinstance(v, ast.Compare)
            and isinstance(v.left, ast.Call)
            and _func_name(v.left) == "len"
            and v.left.args
            and isinstance(v.ops[0], ast.Eq)
            and isinstance(v.comparators[0], ast.Constant)
            and v.comparators[0].value == 11
        }
        if eleven and isinstance(node.op, ast.And):
            for v in node.values:
                called_on = v.func if isinstance(v, ast.Call) else None
                if isinstance(called_on, ast.Attribute) and ast.dump(called_on.value) in eleven:
                    self.cpf_tests.add(v)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        """``cnpj[8:12] == "0001"``"""
        sides = [node.left, *node.comparators]
        eq = all(isinstance(op, ast.Eq | ast.NotEq) for op in node.ops)
        literal = any(isinstance(s, ast.Constant) and s.value == "0001" for s in sides)
        if eq and literal and any(_names_cnpj(s) for s in sides):
            self._add("ODE008", node, "review")
        self.generic_visit(node)

    def _is_stripper(self, fn: ast.AST) -> bool:
        if isinstance(fn, ast.Lambda):
            return _strips_a_parameter(fn, self.compiled)
        return _dotted_name(fn) in self.strippers

    def _check_wrapper(self, node: ast.Call, name: str, receiver: ast.AST | None) -> None:
        args = node.args
        if _dotted_name(node.func) in self.strippers:
            hints = [h for a in args if (h := _letter_hint(a))]
            if hints:
                self._add("ODE006", node, "high" if "high" in hints else "review")
        elif name in {"apply", "map"} and receiver is not None and args:
            if self._is_stripper(args[0]):  # df["CNPJ"].apply(clean)
                self._add("ODE006", node, _letter_hint(receiver))
        elif name == "map" and len(args) >= 2 and self._is_stripper(args[0]):
            self._add("ODE006", node, _letter_hint(args[1]))

    def _check_digits_only(self, node: ast.Call, name: str, receiver: ast.AST | None) -> None:
        """CNPJ only (a CPF has no letters), and always for review: a numeric branch may be fine."""
        args = node.args
        if receiver is None:
            return
        if name in _DIGIT_TESTS:
            if node in self.cpf_tests:
                return
            if not _single_char(receiver) and _names_cnpj(receiver):
                self._add("ODE007", node, "review")
            return
        if name not in {"match", "fullmatch", "search", "findall", "extract", "contains"}:
            return
        if not args or not isinstance(args[0], ast.Constant) or not isinstance(args[0].value, str):
            return
        if _DIGITS_ONLY.match(args[0].value):
            is_str = isinstance(receiver, ast.Attribute) and receiver.attr == "str"
            target = receiver if is_str else (args[1] if len(args) > 1 else None)
            if target is not None and _names_cnpj(target):
                self._add("ODE007", node, "review")


def scan_source(
    source: str, path: str = "<string>", *, imported: Iterable[str] = ()
) -> list[Finding]:
    """Scan one module's source. Raises ``SyntaxError`` for invalid Python.

    ``imported`` names functions of other files that strip non-digits, as called here
    (``"digits"``, ``"utils.digits"``); ``scan_path`` works them out by itself.
    """
    tree = ast.parse(source, filename=path)
    v = _Visitor(tree, imported)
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


def _python_index(files: Iterable[tuple[Path, str]], max_bytes: int) -> dict[str, set[str]]:
    """First pass: for each file, the stripping functions it imports from the others."""
    modules: dict[str, Module] = {}
    for f, rel in files:
        try:
            if f.stat().st_size <= max_bytes:
                modules[rel] = _summary(ast.parse(f.read_text(encoding="utf-8")), rel)
        except (OSError, SyntaxError, ValueError):
            continue  # reported by the second pass
    index = Index(list(modules.values()))
    return {rel: index.visible(m) for rel, m in modules.items()}


def _iter_files(root: Path, excludes: Sequence[str], suffixes: tuple[str, ...]) -> Iterator[Path]:
    if root.is_file():
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if not any(fnmatch.fnmatch(d, pat) for pat in excludes)
        )
        for name in sorted(filenames):
            if name.lower().endswith(suffixes):
                yield Path(dirpath) / name


def scan_path(
    root: str | os.PathLike[str],
    *,
    exclude: Iterable[str] = (),
    ignore_rules: Iterable[str] = (),
    max_bytes: int = DEFAULT_MAX_BYTES,
    sql: bool = False,
    dialect: str | None = None,
) -> ScanReport:
    """Scan ``.py`` files under ``root`` (a directory or a single file).

    With ``sql=True``, ``.sql`` files are scanned too (extra ``sql``), using ``dialect``.
    """
    base = Path(root)
    if not base.exists():
        raise ConfigurationError("path does not exist")
    ignored = set(ignore_rules)
    unknown = ignored - RULES.keys()
    if unknown:
        raise ConfigurationError(f"unknown rule(s): {sorted(unknown)}")
    if sql:
        from .sql import check_dialect

        check_dialect(dialect)
    suffixes = (".py", ".sql") if sql else (".py",)
    excludes = (*DEFAULT_EXCLUDES, *exclude)
    report = ScanReport()
    anchor = base if base.is_dir() else base.parent
    found_files = [
        (f, f.relative_to(anchor).as_posix()) for f in _iter_files(base, excludes, suffixes)
    ]
    files = [
        (f, rel) for f, rel in found_files if not any(fnmatch.fnmatch(rel, p) for p in exclude)
    ]
    python = [(f, rel) for f, rel in files if f.suffix.lower() == ".py" and not f.is_symlink()]
    imported = _python_index(python, max_bytes)
    for f, rel in files:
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
            if sql and f.suffix.lower() == ".sql":
                from .sql import UnsupportedSQL, scan_sql

                try:
                    found = scan_sql(source, rel, dialect=dialect)
                except UnsupportedSQL:
                    report.skipped.append(SkippedFile(rel, "UNSUPPORTED_SQL"))
                    continue
            else:
                found = scan_source(source, rel, imported=imported.get(rel, ()))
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
