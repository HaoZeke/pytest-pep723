"""Parse PEP 723 inline script metadata and extract imports from Python files."""

from __future__ import annotations

import ast
import os
import re
import stat
import sys
import tokenize
from collections.abc import Mapping
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from packaging.markers import Marker, UndefinedComparison, UndefinedEnvironmentName
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

# Canonical block regex from the inline-script-metadata spec. Newlines are
# normalized to LF first: `$` does not consume a carriage return, so a CRLF
# file would otherwise fail to match.
_PEP723_RE = re.compile(
    r"(?m)^# /// (?P<type>[a-zA-Z0-9-]+)$\s(?P<content>(^#(| .*)$\s)+)^# ///$"
)

# Well-known top-level import -> PyPI package mapping for packages where
# the import name differs from the pip name.
IMPORT_TO_PKG: dict[str, str] = {
    "PIL": "pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "yaml": "pyyaml",
    "bs4": "beautifulsoup4",
    "attr": "attrs",
    "Bio": "biopython",
    "gi": "pygobject",
    "Crypto": "pycryptodome",
    "serial": "pyserial",
    "usb": "pyusb",
    "wx": "wxpython",
    "pkg_resources": "setuptools",
    "dateutil": "python-dateutil",
    # google-api-python-client imports as googleapiclient. The top-level
    # ``google`` namespace is shared by many distributions.
    "googleapiclient": "google-api-python-client",
    "IPython": "ipython",
    "skimage": "scikit-image",
    "mpl_toolkits": "matplotlib",
    "adjustText": "adjusttext",
    "resvg": "resvg-py",
}

# Standard library modules -- use sys.stdlib_module_names on 3.10+.
STDLIB: frozenset[str] = frozenset(
    getattr(sys, "stdlib_module_names", set())
    | {
        # Fallback for older Pythons missing stdlib_module_names
        "sys",
        "os",
        "pathlib",
        "logging",
        "re",
        "json",
        "math",
        "functools",
        "itertools",
        "collections",
        "typing",
        "dataclasses",
        "abc",
        "io",
        "warnings",
        "contextlib",
        "copy",
        "enum",
        "textwrap",
        "shutil",
        "subprocess",
        "tempfile",
        "argparse",
        "unittest",
        "hashlib",
        "struct",
        "operator",
        "importlib",
        "inspect",
        "string",
        "glob",
        "fnmatch",
        "time",
        "datetime",
        "calendar",
        "random",
        "statistics",
        "decimal",
        "fractions",
        "numbers",
        "array",
        "queue",
        "threading",
        "multiprocessing",
        "concurrent",
        "socket",
        "http",
        "urllib",
        "email",
        "html",
        "xml",
        "csv",
        "configparser",
        "pprint",
        "traceback",
        "pickle",
        "shelve",
        "sqlite3",
        "gzip",
        "zipfile",
        "tarfile",
        "lzma",
        "bz2",
        "site",
        "sysconfig",
        "platform",
        "signal",
        "ctypes",
        "weakref",
        "types",
        "gc",
        "dis",
        "ast",
        "token",
        "tokenize",
        "pdb",
        "profile",
        "cProfile",
        "timeit",
        "resource",
        "errno",
        "select",
        "selectors",
        "mmap",
        "codecs",
        "locale",
        "gettext",
        "unicodedata",
        "stringprep",
        "readline",
        "rlcompleter",
        "difflib",
        "pydoc",
        "doctest",
        "secrets",
        "uuid",
        "base64",
        "binascii",
        "hmac",
        "ssl",
        "ftplib",
        "poplib",
        "imaplib",
        "smtplib",
        "xmlrpc",
        "asyncio",
        "__future__",
        "tomllib",
    }
)


class PEP723MetadataError(ValueError):
    """A PEP 723 script block is present but cannot be validated."""


def _prepare_source(source: str) -> str:
    """Drop a leading UTF-8 BOM and normalize whole-file newlines to LF.

    CRLF is always a newline. A lone CR is a newline only in a CR-only file.
    Rewriting an embedded CR inside an LF file splits one metadata line into
    two and can invent a dependency the block does not contain.
    """
    if source.startswith("\ufeff"):
        source = source[1:]
    source = source.replace("\r\n", "\n")
    if "\n" not in source:
        source = source.replace("\r", "\n")
    return source


def _toml_from_block(content: str) -> str:
    """Strip the leading ``#`` and one space, if present, from each line.

    Lines are split on ``\\n`` only. ``str.splitlines`` also breaks on
    U+2028, VT, FF, and CR, which the PEP 723 grammar treats as ordinary
    characters and which would strip a second ``#`` prefix.
    """
    parts: list[str] = []
    lines = content.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    for raw in lines:
        if raw.startswith("# "):
            parts.append(raw[2:])
        elif raw.startswith("#"):
            parts.append(raw[1:])
        else:
            raise PEP723MetadataError("PEP 723 block contains a non-comment line")
        parts.append("\n")
    return "".join(parts)


def read_pep723_metadata(source: str) -> dict[str, object] | None:
    """Return the ``script`` TOML table, or ``None`` when no block is present.

    Raise ``PEP723MetadataError`` for multiple ``script`` blocks or TOML that
    ``tomllib`` rejects. Ignore unclosed blocks as PEP 723 requires.
    """
    matches = [
        match
        for match in _PEP723_RE.finditer(_prepare_source(source))
        if match.group("type") == "script"
    ]
    if not matches:
        return None
    if len(matches) > 1:
        raise PEP723MetadataError(
            "multiple PEP 723 'script' blocks; the specification requires one"
        )
    try:
        data = tomllib.loads(_toml_from_block(matches[0].group("content")))
    except tomllib.TOMLDecodeError as exc:
        raise PEP723MetadataError(f"malformed PEP 723 TOML: {exc}") from exc
    except RecursionError as exc:
        raise PEP723MetadataError("PEP 723 TOML is too deeply nested") from exc
    if not isinstance(data, dict):
        raise PEP723MetadataError("PEP 723 script metadata must be a TOML table")
    return data


def has_pep723_block(source: str) -> bool:
    """Check whether source contains a PEP 723 script metadata block.

    A block that is present but invalid still counts, so the caller can
    report the metadata error instead of skipping the file.
    """
    try:
        return read_pep723_metadata(source) is not None
    except PEP723MetadataError:
        return True


def _marker_applies(marker: Marker) -> bool:
    """Return whether a PEP 508 marker is true in this interpreter."""
    try:
        try:
            # PEP 723 dependencies are requirements, not core metadata.
            return bool(marker.evaluate(context="requirement"))
        except TypeError:
            return bool(marker.evaluate())
    except (UndefinedComparison, UndefinedEnvironmentName) as exc:
        raise PEP723MetadataError(f"unreadable environment marker: {exc}") from exc


def _dependency_name(spec: str) -> str | None:
    """Return the canonical name, or None when the marker excludes it."""
    try:
        requirement = Requirement(spec)
    except InvalidRequirement as exc:
        raise PEP723MetadataError(
            f"invalid PEP 508 dependency {spec!r}: {exc}"
        ) from exc
    if requirement.marker is not None and not _marker_applies(requirement.marker):
        return None
    return canonicalize_name(requirement.name)


def parse_pep723_deps(source: str) -> set[str]:
    """Extract PEP 503 names from a PEP 723 script block.

    Version specifiers, extras, and URL references are stripped. A requirement
    whose environment marker is false here is omitted, because a script runner
    will not install it. Canonical names are lowercase, with each run of
    hyphens, underscores and periods replaced by a single hyphen.
    """
    meta = read_pep723_metadata(source)
    if not meta or "dependencies" not in meta:
        return set()
    deps = meta["dependencies"]
    if not isinstance(deps, list):
        raise PEP723MetadataError("PEP 723 dependencies must be an array")
    names: set[str] = set()
    for item in deps:
        if not isinstance(item, str):
            raise PEP723MetadataError("PEP 723 dependency entries must be strings")
        name = _dependency_name(item)
        if name is not None:
            names.add(name)
    return names


def _imports_from_tree(tree: ast.AST) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                modules.add(node.module.split(".")[0])
    return modules


def extract_imports(source: str) -> set[str]:
    """Extract all top-level package names from import statements in source."""
    try:
        tree = ast.parse(_prepare_source(source))
    except (SyntaxError, ValueError):
        return set()
    return _imports_from_tree(tree)


def normalize_import_to_pkg(
    imp: str,
    extra_mappings: Mapping[str, str] | None = None,
) -> str:
    """Map an import name to the canonical PyPI package name."""
    if extra_mappings and imp in extra_mappings:
        raw = extra_mappings[imp]
    elif imp in IMPORT_TO_PKG:
        raw = IMPORT_TO_PKG[imp]
    else:
        raw = imp
    return canonicalize_name(raw)


def check_script(
    source: str,
    ignore_imports: frozenset[str] = frozenset(),
    extra_mappings: Mapping[str, str] | None = None,
) -> list[str]:
    """Check a PEP 723 script for uncovered imports.

    Returns import names that are not covered by the declared inline
    dependencies, the standard library, or the ignore set.

    Raises PEP723MetadataError when the block is invalid or the script
    cannot be parsed, so a check is never reported as passed without
    reading both the metadata and the import graph.
    """
    prepared = _prepare_source(source)
    declared = parse_pep723_deps(prepared)
    try:
        tree = ast.parse(prepared)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise PEP723MetadataError(
            f"script is not valid Python; imports were not checked: {exc}"
        ) from exc
    missing: list[str] = []
    for imp in sorted(_imports_from_tree(tree)):
        if imp in STDLIB or imp in ignore_imports:
            continue
        if normalize_import_to_pkg(imp, extra_mappings) not in declared:
            missing.append(imp)
    return missing


def read_python_source(path: Path) -> str:
    """Read a script, honoring its encoding cookie and a leading BOM.

    Invalid cookies fall back to UTF-8, which is the language default.
    """
    try:
        with tokenize.open(path) as handle:
            return handle.read()
    except (SyntaxError, LookupError):
        return path.read_text(encoding="utf-8-sig")


def _is_regular_inside(path: Path, root: Path) -> bool:
    """True when ``path`` is a regular file whose real path stays under ``root``.

    Symlinks that resolve outside ``root`` are rejected before they are
    opened. FIFOs and device nodes are not regular files; opening them can
    block forever.
    """
    try:
        resolved = path.resolve()
        resolved.relative_to(root)
        info = resolved.stat()
    except (OSError, RuntimeError, ValueError):
        return False
    return stat.S_ISREG(info.st_mode)


def find_pep723_scripts(root: Path) -> list[Path]:
    """Recursively find .py files under root with PEP 723 script blocks.

    Directory symlinks are not followed. A file symlink is kept only when its
    target is a regular file inside ``root``.
    """
    try:
        root_resolved = root.resolve()
    except (OSError, RuntimeError):
        return []
    if not root_resolved.is_dir():
        return []
    candidates: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
        dirnames[:] = [name for name in dirnames if name != "__pycache__"]
        for name in filenames:
            if name.endswith(".py"):
                candidates.append(Path(dirpath) / name)
    scripts: list[Path] = []
    for py_file in candidates:
        if not _is_regular_inside(py_file, root_resolved):
            continue
        try:
            content = read_python_source(py_file)
        except (OSError, UnicodeDecodeError):
            continue
        if has_pep723_block(content):
            scripts.append(py_file)
    scripts.sort()
    return scripts
