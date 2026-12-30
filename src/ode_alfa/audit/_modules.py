"""Which functions of a scanned tree strip non-digits, and under what names each file sees them.

Imports are resolved by path only, inside the scanned folder; nothing is imported or executed. A
name that cannot be resolved to a single answer is left out.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(slots=True)
class Module:
    name: str  # dotted path from the scanned folder
    is_package: bool
    strippers: set[str]  # top-level functions that strip a parameter
    defined: set[str]  # every other top-level name, which hides an import of the same name
    imports: list[tuple[str, str | None, str]] = field(default_factory=list)
    # (module, name or None for a plain "import module", local alias)


def dotted(path: str) -> tuple[str, bool]:
    parts = path.removesuffix(".py").split("/")
    if parts[-1] == "__init__":
        return ".".join(parts[:-1]), True
    return ".".join(parts), False


def summarize(tree: ast.Module, path: str, strips: Callable[[ast.AST], bool]) -> Module:
    name, is_package = dotted(path)
    functions: dict[str, list[bool]] = {}
    defined: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            functions.setdefault(node.name, []).append(strips(node))
        elif isinstance(node, ast.ClassDef):
            defined.add(node.name)
        elif isinstance(node, ast.Assign):
            defined |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    strippers = {n for n, v in functions.items() if all(v)} - defined
    mod = Module(name, is_package, strippers, defined | (functions.keys() - strippers))
    package = name.split(".") if is_package else name.split(".")[:-1]
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Import):
            for a in sub.names:
                mod.imports.append((a.name, None, a.asname or a.name))
        elif isinstance(sub, ast.ImportFrom):
            base = sub.module or ""
            if sub.level:
                up = package[: len(package) - (sub.level - 1)]
                base = ".".join([p for p in up if p] + ([base] if base else []))
            for a in sub.names:
                mod.imports.append((base, a.name, a.asname or a.name))
    return mod


class Index:
    """Resolves imported names to stripping functions, following re-exports."""

    def __init__(self, modules: list[Module]) -> None:
        self._by_name: dict[str, list[Module]] = {}
        for m in modules:
            parts = m.name.split(".")
            for i in range(len(parts)):  # "src.pkg.util" is also reachable as "pkg.util"
                self._by_name.setdefault(".".join(parts[i:]), []).append(m)
        self._exports = {m.name: set(m.strippers) for m in modules}
        changed = True
        while changed:
            changed = False
            for m in modules:
                new = {
                    alias
                    for base, name, alias in m.imports
                    if name and alias not in m.defined and self._strips(base, name)
                }
                if not new <= self._exports[m.name]:
                    self._exports[m.name] |= new
                    changed = True

    def _find(self, dotted_name: str) -> list[Module]:
        found = self._by_name.get(dotted_name, [])
        exact = [m for m in found if m.name == dotted_name]
        return exact or found

    def _strips(self, module: str, name: str) -> bool:
        found = self._find(module)
        return bool(found) and all(name in self._exports[m.name] for m in found)

    def visible(self, module: Module) -> set[str]:
        """Names, plain or dotted, that call a stripping function defined in another file."""
        out: set[str] = set()
        for base, name, alias in module.imports:
            if alias in module.defined or alias in module.strippers:
                continue
            if name and self._strips(base, name):
                out.add(alias)
                continue
            target = f"{base}.{name}" if name and base else (name or base)
            found = self._find(target)
            if found:
                common = set.intersection(*(self._exports[m.name] for m in found))
                out |= {f"{alias}.{f}" for f in common}
        return out
