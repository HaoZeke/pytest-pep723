"""Tests for the extraction/parsing logic."""

import os
from pathlib import Path

import pytest

from pytest_pep723.extract import (
    IMPORT_TO_PKG,
    PEP723MetadataError,
    check_script,
    extract_imports,
    find_pep723_scripts,
    has_pep723_block,
    normalize_import_to_pkg,
    parse_pep723_deps,
    read_pep723_metadata,
    read_python_source,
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

    def test_embedded_cr_does_not_invent_dependency(self):
        """A lone CR inside an LF script must not become another TOML line.

        ``_prepare_source`` used to rewrite every CR to LF, so a crafted
        comment could declare a package the newline-oriented grammar never
        contained. The import then looked covered.
        """
        source = (
            '# /// script\n# x = 1 #\r# dependencies = ["numpy"]\n# ///\nimport numpy\n'
        )
        with pytest.raises(PEP723MetadataError):
            check_script(source)

    def test_cr_only_newlines_still_parse(self):
        source = '# /// script\r# dependencies = ["click"]\r# ///\rimport click\r'
        assert parse_pep723_deps(source) == {"click"}
        assert check_script(source) == []

    def test_false_environment_marker_does_not_cover_import(self):
        source = (
            "# /// script\n"
            "# dependencies = [\"numpy; sys_platform == 'win32'\"]\n"
            "# ///\n"
            "import numpy\n"
        )
        assert parse_pep723_deps(source) == set()
        assert check_script(source) == ["numpy"]

    def test_true_environment_marker_covers_import(self):
        source = (
            "# /// script\n"
            "# dependencies = [\"numpy; sys_platform != 'win32'\"]\n"
            "# ///\n"
            "import numpy\n"
        )
        assert parse_pep723_deps(source) == {"numpy"}
        assert check_script(source) == []

    def test_google_namespace_is_not_google_api_client(self):
        covered = (
            "# /// script\n"
            '# dependencies = ["google-api-python-client"]\n'
            "# ///\n"
            "import googleapiclient\n"
        )
        assert check_script(covered) == []
        leaked = (
            "# /// script\n"
            '# dependencies = ["google-api-python-client"]\n'
            "# ///\n"
            "from google.cloud import storage\n"
        )
        assert check_script(leaked) == ["google"]

    def test_deeply_nested_toml_is_metadata_error(self):
        nested = "[" * 800 + "1" + "]" * 800
        source = f"# /// script\n# a = {nested}\n# ///\n"
        with pytest.raises(PEP723MetadataError):
            read_pep723_metadata(source)
        assert has_pep723_block(source)


class TestDiscoverySafety:
    def test_symlink_to_outside_file_is_ignored(self, tmp_path: Path):
        outside = tmp_path.parent / f"{tmp_path.name}-outside"
        outside.mkdir()
        try:
            secret = outside / "secret.py"
            secret.write_text(
                '# /// script\n# dependencies = ["click"]\n# ///\nimport numpy\n'
            )
            root = tmp_path / "scripts"
            root.mkdir()
            (root / "ok.py").write_text(
                '# /// script\n# dependencies = ["click"]\n# ///\nimport click\n'
            )
            (root / "also.py").symlink_to(root / "ok.py")
            (root / "leak.py").symlink_to(secret)
            assert find_pep723_scripts(root) == [root / "also.py", root / "ok.py"]
        finally:
            secret_parent = outside
            if secret_parent.exists():
                for child in secret_parent.iterdir():
                    child.unlink()
                secret_parent.rmdir()

    def test_fifo_is_not_opened(self, tmp_path: Path):
        os.mkfifo(tmp_path / "block.py")
        ok = tmp_path / "ok.py"
        ok.write_text('# /// script\n# dependencies = ["click"]\n# ///\nimport click\n')
        assert find_pep723_scripts(tmp_path) == [ok]

    def test_latin1_coding_cookie(self, tmp_path: Path):
        path = tmp_path / "latin.py"
        path.write_bytes(
            b"# coding: latin-1\n"
            b"# /// script\n"
            b'# dependencies = ["click"]\n'
            b"# ///\n"
            b"import numpy\n"
            b"# na\xefve\n"
        )
        source = read_python_source(path)
        assert "numpy" in check_script(source)
