"""Tests for the extraction/parsing logic."""

from pathlib import Path

import pytest

from pytest_pep723.extract import (
    IMPORT_TO_PKG,
    PEP723MetadataError,
    check_script,
    extract_imports,
    has_pep723_block,
    normalize_import_to_pkg,
    parse_pep723_deps,
)

FIXTURES = Path(__file__).parent / "fixtures"


class TestHasPEP723Block:
    def test_present(self):
        source = (FIXTURES / "good_script.py").read_text()
        assert has_pep723_block(source)

    def test_absent(self):
        source = (FIXTURES / "no_script_block.py").read_text()
        assert not has_pep723_block(source)


class TestParseDeps:
    def test_multiline_deps(self):
        source = (FIXTURES / "good_script.py").read_text()
        deps = parse_pep723_deps(source)
        assert deps == {"click", "numpy", "requests"}

    def test_singleline_deps(self):
        source = (FIXTURES / "singleline_deps.py").read_text()
        deps = parse_pep723_deps(source)
        assert deps == {"pandas", "numpy", "matplotlib"}

    def test_compat_release_operator(self):
        source = (FIXTURES / "compat_release_deps.py").read_text()
        deps = parse_pep723_deps(source)
        assert deps == {"ase", "click", "numpy"}

    def test_no_block(self):
        source = (FIXTURES / "no_script_block.py").read_text()
        assert parse_pep723_deps(source) == set()

    def test_version_specs_stripped(self):
        source = (
            "# /// script\n# dependencies = [\n"
            '#   "foo>=1.2",\n#   "bar[extra]~=3.0",\n# ]\n# ///'
        )
        deps = parse_pep723_deps(source)
        assert deps == {"foo", "bar"}


class TestExtractImports:
    def test_basic(self):
        source = (FIXTURES / "good_script.py").read_text()
        imports = extract_imports(source)
        assert "click" in imports
        assert "numpy" in imports
        assert "requests" in imports
        assert "sys" in imports

    def test_from_import(self):
        source = "from sklearn.linear_model import LinearRegression"
        imports = extract_imports(source)
        assert imports == {"sklearn"}

    def test_relative_import_ignored(self):
        source = "from . import foo"
        imports = extract_imports(source)
        assert imports == set()

    def test_syntax_error(self):
        assert extract_imports("def (broken") == set()


class TestNormalize:
    def test_known_mapping(self):
        assert normalize_import_to_pkg("PIL") == "pillow"
        assert normalize_import_to_pkg("sklearn") == "scikit-learn"

    def test_underscore_to_dash(self):
        assert normalize_import_to_pkg("my_package") == "my-package"

    def test_passthrough(self):
        assert normalize_import_to_pkg("requests") == "requests"


class TestCheckScript:
    def test_good_script(self):
        source = (FIXTURES / "good_script.py").read_text()
        assert check_script(source) == []

    def test_bad_script(self):
        source = (FIXTURES / "bad_script.py").read_text()
        missing = check_script(source)
        assert "numpy" in missing
        assert "requests" in missing

    def test_import_name_mismatch(self):
        source = (FIXTURES / "import_name_mismatch.py").read_text()
        assert check_script(source) == []

    def test_ignore_imports(self):
        source = (FIXTURES / "bad_script.py").read_text()
        missing = check_script(source, ignore_imports=frozenset(["numpy", "requests"]))
        assert missing == []

    def test_compat_release(self):
        source = (FIXTURES / "compat_release_deps.py").read_text()
        assert check_script(source) == []

    def test_singleline(self):
        source = (FIXTURES / "singleline_deps.py").read_text()
        assert check_script(source) == []

    def test_crlf_and_bom(self):
        source = (FIXTURES / "good_script.py").read_text().replace("\n", "\r\n")
        assert parse_pep723_deps(source) == {"click", "numpy", "requests"}
        assert check_script(source) == []
        bom = '\ufeff# /// script\n# dependencies = ["click"]\n# ///\nimport click\n'
        assert parse_pep723_deps(bom) == {"click"}
        assert check_script(bom) == []

    def test_single_quotes_and_comments(self):
        source = (
            "# /// script\n"
            "# dependencies = [\n"
            "#   'click',\n"
            '#   "numpy", # "requests"\n'
            "# ]\n"
            "# ///\n"
        )
        assert parse_pep723_deps(source) == {"click", "numpy"}

    def test_url_and_canonical_name(self):
        source = (
            "# /// script\n"
            '# dependencies = ["python_dateutil", "requests @ https://example.com/r.whl"]\n'
            "# ///\n"
            "import dateutil\n"
            "import requests\n"
        )
        assert parse_pep723_deps(source) == {"python-dateutil", "requests"}
        assert check_script(source) == []

    def test_multiple_blocks_error(self):
        source = (
            '# /// script\n# dependencies = ["click"]\n# ///\n'
            "import click\n"
            '# /// script\n# dependencies = ["numpy"]\n# ///\n'
        )
        with pytest.raises(PEP723MetadataError, match="multiple"):
            parse_pep723_deps(source)

    def test_malformed_toml_error(self):
        source = "# /// script\n# dependencies = [\n# ///\nimport click\n"
        with pytest.raises(PEP723MetadataError, match="malformed"):
            parse_pep723_deps(source)
        assert has_pep723_block(source)

    def test_substring_is_not_a_block(self):
        source = 'x = "# /// script"\nimport numpy\n'
        assert not has_pep723_block(source)
        assert parse_pep723_deps(source) == set()

    def test_unclosed_block_is_ignored(self):
        source = '# /// script\n# dependencies = ["click"]\nimport click\n'
        assert not has_pep723_block(source)

    def test_syntax_error_does_not_pass(self):
        source = '# /// script\n# dependencies = ["click"]\n# ///\ndef (broken\n'
        with pytest.raises(PEP723MetadataError, match="not valid Python"):
            check_script(source)

    def test_null_byte_does_not_pass(self):
        source = '# /// script\n# dependencies = ["click"]\n# ///\nimport click\n\0'
        assert extract_imports(source) == set()
        with pytest.raises(PEP723MetadataError):
            check_script(source)

    def test_does_not_execute_script(self):
        source = (
            '# /// script\n# dependencies = ["click"]\n# ///\n'
            "import click\n"
            "raise SystemExit('executed')\n"
        )
        assert check_script(source) == []

    def test_extra_mapping_is_local(self):
        snapshot = dict(IMPORT_TO_PKG)
        mapped = '# /// script\n# dependencies = ["custom-gi"]\n# ///\nimport gi\n'
        assert check_script(mapped, extra_mappings={"gi": "custom-gi"}) == []
        assert IMPORT_TO_PKG == snapshot
        builtin = '# /// script\n# dependencies = ["pygobject"]\n# ///\nimport gi\n'
        assert check_script(builtin) == []

    def test_tool_table(self):
        source = (
            "# /// script\n"
            '# dependencies = ["click"]\n'
            "#\n"
            "# [tool.uv]\n"
            '# exclude-newer = "2024-01-01T00:00:00Z"\n'
            "# ///\n"
            "import click\n"
        )
        assert check_script(source) == []
