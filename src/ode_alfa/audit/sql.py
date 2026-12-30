"""SQL side of the scanner (optional extra: ``pip install "ode-alfa[sql]"``).

Statements are parsed with sqlglot and never executed. The rules are the same as for Python,
applied to columns whose names look like identifiers. dbt/Jinja tags are blanked before parsing.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ..errors import ConfigurationError, MissingDependencyError
from .scanner import (
    _DIGITS_ONLY,
    _NONDIGIT,
    RULES,
    Confidence,
    Finding,
    _carries_letters,
    _hint,
)

_IGNORE = re.compile(r"--\s*ode-alfa:\s*ignore(?:\[([A-Z0-9, ]+)\])?")
_JINJA_VALUE = re.compile(r"\{\{.*?\}\}", re.S)
_JINJA_OTHER = re.compile(r"\{%.*?%\}|\{\{-?\s*config\(.*?\}\}|\{#.*?#\}", re.S)


class UnsupportedSQL(ValueError):
    """The parser gave up on a statement that mentions an identifier."""


def _sqlglot() -> tuple[Any, Any]:
    try:
        import sqlglot
        from sqlglot import exp
    except ImportError:
        raise MissingDependencyError(
            'SQL scanning needs sqlglot: pip install "ode-alfa[sql]"'
        ) from None
    return sqlglot, exp


def check_dialect(dialect: str | None) -> None:
    """Fail early when sqlglot is missing or the dialect is unknown."""
    sqlglot, _ = _sqlglot()
    try:
        sqlglot.Dialect.get_or_raise(dialect)
    except ValueError:
        raise ConfigurationError(f"unknown SQL dialect {dialect!r}") from None


def _blank_jinja(source: str) -> str:
    """Replace Jinja tags, keeping line breaks so that line numbers stay right."""
    source = _JINJA_OTHER.sub(lambda m: "\n" * m.group().count("\n") or " ", source)
    return _JINJA_VALUE.sub(lambda m: "jinja_value" + "\n" * m.group().count("\n"), source)


def scan_sql(source: str, path: str = "<string>", *, dialect: str | None = None) -> list[Finding]:
    """Scan one SQL script. Raises ``ValueError`` when it cannot be parsed."""
    sqlglot, exp = _sqlglot()
    # These yield something other than the identifier's text: LENGTH(cnpj), COUNT(cnpj)...
    opaque = (exp.Length, exp.Count, exp.Predicate, exp.Case, exp.If, exp.Query)
    numeric = {
        *exp.DataType.INTEGER_TYPES,
        *exp.DataType.FLOAT_TYPES,
        *exp.DataType.NUMERIC_TYPES,
    }

    def names(node: Any) -> list[Any]:
        """Identifiers of the columns whose text flows into ``node``."""
        if node is None:
            return []
        found = []
        for n in node.walk(prune=lambda n: isinstance(n, opaque)):
            if isinstance(n, exp.Column) and not any(
                isinstance(p, opaque) for p in _between(n, node)
            ):
                found.append(n.this)
        return found

    def _between(n: Any, top: Any) -> list[Any]:
        out = []
        while n is not None:
            out.append(n)
            if n is top:
                break
            n = n.parent
        return out

    hits: set[tuple[str, int, int, Confidence]] = set()

    def add(
        rule: str,
        idents: list[Any],
        *,
        letters: bool = False,
        review: bool = False,
        cpf: bool = True,
    ) -> None:
        for ident in idents:
            conf = _hint(ident.name)
            if conf is None or (letters and not _carries_letters(ident.name)):
                continue
            if not cpf and conf == "high" and not _carries_letters(ident.name):
                continue  # a CPF has no letters to lose
            line, end = ident.meta.get("line", 1), ident.meta.get("col", 1)
            col = max(end - len(ident.name) + 1, 1)
            hits.add((rule, line, col, "review" if review else conf))

    def text(node: Any) -> str | None:
        if isinstance(node, exp.Literal | exp.RawString) and isinstance(node.this, str):
            # MySQL-like dialects need '\\D' to write \D
            return node.this.replace("\\\\", "\\")
        return None

    def numeric_type(node: Any) -> bool:
        return isinstance(node, exp.DataType) and node.this in numeric

    logger = logging.getLogger("sqlglot")
    previous = logger.disabled
    logger.disabled = True  # its warnings quote the statement
    try:
        statements = sqlglot.parse(_blank_jinja(source), read=dialect)
    except sqlglot.errors.SqlglotError:
        raise ValueError("cannot parse SQL") from None
    finally:
        logger.disabled = previous

    for statement in statements:
        if statement is None:
            continue
        for node in statement.walk():
            if isinstance(node, exp.Command):
                if _hint(node.sql()):
                    raise UnsupportedSQL("unsupported SQL statement")
            elif isinstance(node, exp.Cast) and numeric_type(node.to):  # includes TRY_CAST
                add("ODE001", names(node.this))
            elif isinstance(node, exp.Convert) and numeric_type(node.this):
                add("ODE001", names(node.expression))
            elif isinstance(node, exp.ToNumber):
                add("ODE001", names(node.this))
            elif isinstance(node, exp.RegexpReplace):
                pattern, new = text(node.expression), node.args.get("replacement")
                if pattern and _NONDIGIT.match(pattern) and (new is None or text(new) == ""):
                    add("ODE002", names(node.this), cpf=False)
            elif isinstance(node, exp.ColumnDef) and numeric_type(node.args.get("kind")):
                add("ODE003", [node.this])
            elif isinstance(node, exp.AlterColumn) and numeric_type(node.args.get("dtype")):
                target = node.this
                add("ODE003", [target.this if isinstance(target, exp.Column) else target])
            elif isinstance(node, exp.Pad):
                if node.args.get("is_left") and text(node.args.get("fill_pattern")) == "0":
                    add("ODE005", names(node.this))
            elif isinstance(node, exp.Right):  # RIGHT(REPLICATE('0', 14) + cnpj, 14)
                zeros = [text(r.this) for r in node.this.find_all(exp.Repeat)]
                zeros += [text(lit) for lit in node.this.find_all(exp.Literal)]
                if any(z and set(z) == {"0"} for z in zeros):
                    add("ODE005", names(node.this))
            elif isinstance(node, exp.RegexpLike | exp.RegexpExtract):
                pattern = text(node.expression)
                if pattern and _DIGITS_ONLY.match(pattern):
                    add("ODE007", names(node.this), letters=True, review=True)
            elif isinstance(node, exp.EQ | exp.NEQ):
                for one, other in ((node.this, node.expression), (node.expression, node.this)):
                    if text(one) == "0001":
                        add("ODE008", names(other), letters=True, review=True)

    lines = source.splitlines()
    out = []
    for rule, line, col, conf in sorted(hits, key=lambda h: (h[1], h[2], h[0])):
        m = _IGNORE.search(lines[line - 1]) if 0 < line <= len(lines) else None
        if m and (m.group(1) is None or rule in {r.strip() for r in m.group(1).split(",")}):
            continue
        out.append(Finding(rule, path, line, col, conf, RULES[rule]))
    return out
