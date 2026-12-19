"""Pytest plugin for PEP 723 inline script dependency validation.

Automatically discovers Python files containing PEP 723 ``# /// script``
metadata blocks and verifies that every import is covered by the declared
inline dependencies.

Configuration (``pyproject.toml``)::

    [tool.pytest.ini_options]
    pep723_paths = ["src/mypkg"]
    pep723_ignore_imports = ["mypkg"]
    pep723_extra_mappings = ["gi=pygobject"]

Or via CLI::

    pytest --pep723-check --pep723-paths src/mypkg

When ``pep723_paths`` / ``--pep723-paths`` is omitted, every ``.py`` file
pytest already collects is eligible. Configured paths are scanned even when
they sit outside pytest's ``testpaths`` or positional arguments.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pytest_pep723.extract import (
    PEP723MetadataError,
    check_script,
    find_pep723_scripts,
    has_pep723_block,
    read_python_source,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("pep723", "PEP 723 inline script validation")
    group.addoption(
        "--pep723-check",
        action="store_true",
        default=False,
        help="Enable PEP 723 inline script dependency checks.",
    )
    group.addoption(
        "--pep723-paths",
        action="append",
        default=[],
        help="Directories to scan for PEP 723 scripts (repeatable).",
    )
    group.addoption(
        "--pep723-ignore",
        action="append",
        default=[],
        help="Import names to ignore (repeatable). Internal packages, conda-only deps.",
    )
    parser.addini(
        "pep723_paths",
        type="linelist",
        help="Directories to scan for PEP 723 scripts.",
    )
    parser.addini(
        "pep723_ignore_imports",
        type="linelist",
        help="Import names to ignore (internal packages, conda-only deps).",
    )
    parser.addini(
        "pep723_extra_mappings",
        type="linelist",
        help="Extra import=package mappings, one per line (e.g. 'gi=pygobject').",
    )


def _get_config_paths(config: pytest.Config) -> list[Path]:
    """Resolve scan paths from CLI options or ini config."""
    cli_paths = config.getoption("pep723_paths", [])
    if cli_paths:
        return [Path(p).resolve() for p in cli_paths]
    ini_paths = config.getini("pep723_paths")
    if ini_paths:
        root = config.rootpath
        return [(root / p).resolve() for p in ini_paths]
    return []


def _get_ignore_imports(config: pytest.Config) -> frozenset[str]:
    """Resolve ignore set from CLI options or ini config."""
    cli_ignore: list[str] = config.getoption("pep723_ignore", [])
    ini_ignore: Sequence[str] = config.getini("pep723_ignore_imports")
    return frozenset([*cli_ignore, *ini_ignore])


def _get_extra_mappings(config: pytest.Config) -> dict[str, str]:
    """Read import=package mappings without mutating the built-in table."""
    mappings: Sequence[str] = config.getini("pep723_extra_mappings")
    extra: dict[str, str] = {}
    for entry in mappings:
        if "=" not in entry:
            continue
        imp, pkg = entry.split("=", 1)
        imp, pkg = imp.strip(), pkg.strip()
        if imp and pkg:
            extra[imp] = pkg
    return extra


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "pep723: marks tests as PEP 723 inline script validation.",
    )


def _collector_name(config: pytest.Config, path: Path) -> str:
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(Path(config.rootpath).resolve())
    except ValueError:
        relative = resolved
    return relative.as_posix()


def _scripts_under(root: Path) -> list[Path]:
    if root.is_file():
        if root.suffix != ".py":
            return []
        try:
            content = read_python_source(root)
        except (OSError, UnicodeDecodeError):
            return []
        return [root] if has_pep723_block(content) else []
    if root.is_dir():
        return find_pep723_scripts(root)
    return []


class PEP723File(pytest.File):
    """Collector for a single PEP 723 script file."""

    def __init__(
        self,
        *,
        ignore_imports: frozenset[str],
        extra_mappings: dict[str, str],
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._ignore_imports = ignore_imports
        self._extra_mappings = extra_mappings

    def collect(self):
        yield PEP723Item.from_parent(
            self,
            name="pep723_deps",
            ignore_imports=self._ignore_imports,
            extra_mappings=self._extra_mappings,
        )


class PEP723Item(pytest.Item):
    """Test item that checks one PEP 723 script for uncovered imports."""

    def __init__(
        self,
        *,
        ignore_imports: frozenset[str],
        extra_mappings: dict[str, str],
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._ignore_imports = ignore_imports
        self._extra_mappings = extra_mappings
        self.add_marker("pep723")

    def runtest(self) -> None:
        source = read_python_source(self.path)
        try:
            missing = check_script(
                source,
                ignore_imports=self._ignore_imports,
                extra_mappings=self._extra_mappings,
            )
        except PEP723MetadataError as exc:
            raise PEP723MetadataError(f"{self.path}: {exc}") from exc
        if missing:
            raise PEP723DepError(self.path, missing)

    def repr_failure(self, excinfo, style=None):
        if isinstance(excinfo.value, (PEP723DepError, PEP723MetadataError)):
            return str(excinfo.value)
        return super().repr_failure(excinfo, style)

    def reportinfo(self):
        return self.path, None, f"pep723: {self.path.name}"


class PEP723DepError(Exception):
    """Raised when a PEP 723 script has uncovered imports."""

    def __init__(self, path: Path, missing: list[str]) -> None:
        self.path = path
        self.missing = missing

    def __str__(self) -> str:
        imports = ", ".join(self.missing)
        return (
            f"PEP 723 script {self.path.name} has imports not covered "
            f"by inline dependencies:\n"
            f"  Missing: {imports}\n"
            f"  File: {self.path}\n\n"
            f"Fix: add the missing package(s) to the # /// script "
            f"dependencies block."
        )


def pytest_collect_file(
    file_path: Path,
    parent: pytest.Collector,
) -> PEP723File | None:
    config = parent.config
    if not config.getoption("pep723_check", False):
        return None
    if file_path.suffix != ".py":
        return None

    # Check if file is under any configured scan path
    scan_paths = _get_config_paths(config)
    if scan_paths:
        resolved = file_path.resolve()
        if not any(resolved == sp or sp in resolved.parents for sp in scan_paths):
            return None

    try:
        content = read_python_source(file_path)
    except (OSError, UnicodeDecodeError):
        return None

    if not has_pep723_block(content):
        return None

    return PEP723File.from_parent(
        parent,
        path=file_path,
        ignore_imports=_get_ignore_imports(config),
        extra_mappings=_get_extra_mappings(config),
    )


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(session, config, items) -> None:
    """Collect configured scripts pytest would not walk on its own.

    ``pytest_collect_file`` only runs for files under the invocation args
    or ``testpaths``. ``--pep723-paths`` is not a collection root, so a
    project whose ``testpaths`` is ``tests`` never saw ``scripts/``.
    """
    if not config.getoption("pep723_check", False):
        return
    scan_paths = _get_config_paths(config)
    if not scan_paths:
        return
    seen = {Path(item.path).resolve() for item in items if isinstance(item, PEP723Item)}
    ignore_imports = _get_ignore_imports(config)
    extra_mappings = _get_extra_mappings(config)
    for root in scan_paths:
        if not root.exists():
            continue
        for path in _scripts_under(root):
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            collector = PEP723File.from_parent(
                session,
                path=resolved,
                name=_collector_name(config, resolved),
                ignore_imports=ignore_imports,
                extra_mappings=extra_mappings,
            )
            items.extend(collector.collect())
