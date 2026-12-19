"""Parse PEP 723 inline script metadata and extract imports from Python files."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Mapping
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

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
    "google": "google-api-python-client",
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
    """Drop a leading UTF-8 BOM and normalize CR/CRLF newlines to LF."""
    if source.startswith("\ufeff"):
        source = source[1:]
    return source.replace("\r\n", "\n").replace("\r", "\n")


def _toml_from_block(content: str) -> str:
    """Undo the `# ` comment prefix exactly as the spec describes."""
    parts: list[str] = []
    for line in content.splitlines(keepends=True):
        if line.startswith("# "):
            parts.append(line[2:])
        elif line.startswith("#"):
            parts.append(line[1:])
        else:
            raise PEP723MetadataError("PEP 723 block contains a non-comment line")
    return "".join(parts)


def read_pep723_metadata(source: str) -> dict[str, object] | None:
    """Return the `script` TOML table, or None when no block is present.

    Raises PEP723MetadataError for multiple `script` blocks or TOML that
    `tomllib` rejects. Unclosed blocks are ignored, matching the spec.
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


def _dependency_name(spec: str) -> str:
    try:
        requirement = Requirement(spec)
    except InvalidRequirement as exc:
        raise PEP723MetadataError(
            f"invalid PEP 508 dependency {spec!r}: {exc}"
        ) from exc
    return canonicalize_name(requirement.name)


def parse_pep723_deps(source: str) -> set[str]:
    """Extract PEP 503 names from a PEP 723 script block.

    Version specifiers, extras, URL references, and environment markers are
    stripped. Names are canonicalized (`[-_.]+` to `-`, then lowercased).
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
        names.add(_dependency_name(item))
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
    except (SyntaxError, ValueError) as exc:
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
    """Read a script as UTF-8, stripping a leading BOM."""
    return path.read_text(encoding="utf-8-sig")


def find_pep723_scripts(root: Path) -> list[Path]:
    """Recursively find .py files under root with PEP 723 script blocks."""
    scripts: list[Path] = []
    for py_file in sorted(root.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        try:
            content = read_python_source(py_file)
        except (OSError, UnicodeDecodeError):
            continue
        if has_pep723_block(content):
            scripts.append(py_file)
    return scripts
