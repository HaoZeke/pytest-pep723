# pytest-pep723

[![Tests](https://github.com/HaoZeke/pytest-pep723/actions/workflows/ci.yml/badge.svg)](https://github.com/HaoZeke/pytest-pep723/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pytest-pep723)](https://pypi.org/project/pytest-pep723/)
[![Python](https://img.shields.io/pypi/pyversions/pytest-pep723)](https://pypi.org/project/pytest-pep723/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.19446512.svg)](https://doi.org/10.5281/zenodo.19446512)

A pytest plugin that verifies [PEP 723](https://peps.python.org/pep-0723/)
inline script metadata covers all imports.

When you use `uv run` to dispatch scripts with inline metadata blocks like:

```python
# /// script
# dependencies = [
#   "click",
#   "numpy",
# ]
# ///
```

only the declared dependencies are available at runtime. If you add an
`import readcon` but forget to add `readcon` to the deps block, the script
fails at dispatch time. This plugin catches those gaps statically.

## Installation

```bash
uv add --group dev pytest-pep723
```

## Usage

```bash
# Scan all .py files under src/ for PEP 723 scripts
pytest --pep723-check --pep723-paths src/

# Ignore internal/conda-only packages
pytest --pep723-check --pep723-paths src/ --pep723-ignore mypkg --pep723-ignore ira_mod
```

Or configure in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
pep723_paths = ["src/mypkg"]
pep723_ignore_imports = ["mypkg", "ira_mod"]
pep723_extra_mappings = ["gi=pygobject", "myspecial=my-special-pkg"]
```

Then just:

```bash
pytest --pep723-check
```

## What it checks

For every `.py` file under the configured paths that contains a
`# /// script` block:

1. Parses the declared dependencies from inline metadata
2. Extracts all `import` and `from X import` statements via AST
3. Skips stdlib and ignored imports
4. Maps import names to PyPI package names (handles `PIL` -> `pillow`, etc.)
5. Reports any import not covered by the declared deps

## Features

- Handles multi-line and single-line dependency formats
- Supports all version operators (`>=`, `~=`, `[extras]`, etc.)
- [Built-in mapping](https://pytest-pep723.rgoswami.me/reference/import-mappings.html) for 20+ packages where import name differs from pip name
- Configurable ignore list for internal packages and conda-only deps
- Custom import-to-package mappings via `pep723_extra_mappings`
- Registers a `pep723` marker for selective test runs

## Layout

- `src/pytest_pep723/`: the plugin, with the parser of the metadata and the table of import names
- `tests/`: the test suite and its example scripts
- `docs/orgmode/`: the sources of [the manual](https://pytest-pep723.rgoswami.me)

## Contributing

```bash
git clone https://github.com/HaoZeke/pytest-pep723
cd pytest-pep723
uv sync
uv run pytest -v
uv run ruff check .
```

Releases follow the [shared guide](https://github.com/stackhands/.github/blob/main/RELEASING.md).

## License

MIT
