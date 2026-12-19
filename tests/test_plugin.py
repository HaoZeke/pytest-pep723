"""Integration tests for the pytest plugin using pytester."""

import os
import shutil
import textwrap
from pathlib import Path

import pytest


@pytest.fixture
def good_script_content():
    return textwrap.dedent("""\
        # /// script
        # dependencies = [
        #   "click",
        #   "numpy",
        # ]
        # ///
        import sys
        import click
        import numpy as np
        print("hello")
    """)


@pytest.fixture
def bad_script_content():
    return textwrap.dedent("""\
        # /// script
        # dependencies = [
        #   "click",
        # ]
        # ///
        import sys
        import click
        import numpy as np
        import requests
        print("hello")
    """)


class TestPluginCollection:
    def test_no_collection_without_flag(self, pytester, good_script_content):
        """Without --pep723-check, no PEP 723 items are collected."""
        pytester.makefile(".py", myscript=good_script_content)
        result = pytester.runpytest("--collect-only")
        result.stdout.fnmatch_lines(["*no tests*"])

    def test_collects_with_flag(self, pytester, good_script_content):
        """With --pep723-check, PEP 723 scripts are collected."""
        pytester.makefile(".py", myscript=good_script_content)
        result = pytester.runpytest("--pep723-check", "--collect-only")
        result.stdout.fnmatch_lines(["*pep723_deps*"])

    def test_skips_non_pep723_files(self, pytester):
        """Files without PEP 723 blocks are not collected."""
        pytester.makefile(
            ".py",
            regular="import sys\nprint('hello')\n",
        )
        result = pytester.runpytest("--pep723-check", "--collect-only")
        result.stdout.fnmatch_lines(["*no tests*"])


class TestPluginResults:
    def test_good_script_passes(self, pytester, good_script_content):
        pytester.makefile(".py", myscript=good_script_content)
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0

    def test_bad_script_fails(self, pytester, bad_script_content):
        pytester.makefile(".py", myscript=bad_script_content)
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*FAILED*"])
        result.stdout.fnmatch_lines(["*numpy*"])
        result.stdout.fnmatch_lines(["*requests*"])
        assert result.ret != 0

    def test_bad_script_with_ignore(self, pytester, bad_script_content):
        """Ignored imports should not cause failures."""
        pytester.makefile(".py", myscript=bad_script_content)
        result = pytester.runpytest(
            "--pep723-check",
            "--pep723-ignore=numpy",
            "--pep723-ignore=requests",
            "-v",
        )
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0


class TestPluginPaths:
    def test_path_filter(self, pytester, good_script_content, bad_script_content):
        """Only scripts under --pep723-paths are checked."""
        sub = pytester.mkdir("subdir")
        (sub / "good.py").write_text(good_script_content)
        # Bad script is outside the scanned path
        pytester.makefile(".py", bad=bad_script_content)
        result = pytester.runpytest(
            "--pep723-check",
            f"--pep723-paths={sub}",
            "-v",
        )
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0


class TestIniConfig:
    def test_ini_paths(self, pytester, good_script_content):
        """pep723_paths ini option works."""
        sub = pytester.mkdir("scripts")
        (sub / "myscript.py").write_text(good_script_content)
        pytester.makeini(
            textwrap.dedent("""\
            [pytest]
            pep723_paths =
                scripts
            """)
        )
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0

    def test_ini_ignore(self, pytester, bad_script_content):
        """pep723_ignore_imports ini option works."""
        pytester.makefile(".py", myscript=bad_script_content)
        pytester.makeini(
            textwrap.dedent("""\
            [pytest]
            pep723_ignore_imports =
                numpy
                requests
            """)
        )
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0

    def test_ini_extra_mappings(self, pytester):
        """pep723_extra_mappings ini option works."""
        pytester.makefile(
            ".py",
            myscript=textwrap.dedent("""\
                # /// script
                # dependencies = [
                #   "my-special-pkg",
                # ]
                # ///
                import myspecial
                print("hello")
            """),
        )
        pytester.makeini(
            textwrap.dedent("""\
            [pytest]
            pep723_extra_mappings =
                myspecial=my-special-pkg
            """)
        )
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0


class TestMarker:
    def test_pep723_marker_registered(self, pytester, good_script_content):
        """The pep723 marker is registered and selectable."""
        pytester.makefile(".py", myscript=good_script_content)
        result = pytester.runpytest("--pep723-check", "-m", "pep723", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0


class TestPathsOutsideTestpaths:
    def test_scan_path_is_not_limited_to_testpaths(self, pytester, bad_script_content):
        """pep723_paths is scanned even when testpaths excludes it."""
        tests = pytester.mkdir("tests")
        (tests / "test_dummy.py").write_text("def test_ok():\n    assert True\n")
        scripts = pytester.mkdir("scripts")
        (scripts / "bad.py").write_text(bad_script_content)
        pytester.makeini(
            textwrap.dedent("""\
            [pytest]
            testpaths = tests
            pep723_paths = scripts
            """)
        )
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*FAILED*"])
        result.stdout.fnmatch_lines(["*numpy*"])
        assert result.ret != 0

    def test_bom_file_is_checked(self, pytester):
        content = textwrap.dedent("""\
            # /// script
            # dependencies = ["click"]
            # ///
            import click
        """)
        path = pytester.path / "myscript.py"
        path.write_bytes(b"\xef\xbb\xbf" + content.encode())
        result = pytester.runpytest("--pep723-check", "-v")
        result.stdout.fnmatch_lines(["*PASSED*"])
        assert result.ret == 0


def _outside_dir(pytester, name: str) -> Path:
    path = pytester.path.parent / f"{pytester.path.name}-{name}"
    if path.exists():
        shutil.rmtree(path)
    path.mkdir()
    return path


class TestPathAndCacheSafety:
    def test_directory_symlink_is_not_checked(self, pytester):
        """Collection must not follow a directory symlink out of the project."""
        outside = _outside_dir(pytester, "dirlink")
        try:
            (outside / "bad.py").write_text(
                textwrap.dedent("""\
                    # /// script
                    # dependencies = ["click"]
                    # ///
                    import numpy
                """)
            )
            (pytester.path / "linked").symlink_to(outside, target_is_directory=True)
            pytester.makepyfile(test_ok="def test_ok():\n    assert True\n")
            result = pytester.runpytest("--pep723-check", "-q")
            result.assert_outcomes(passed=1, failed=0)
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_non_utf8_cookie_is_not_skipped(self, pytester):
        path = pytester.path / "myscript.py"
        path.write_bytes(
            b"# coding: latin-1\n"
            b"# /// script\n"
            b'# dependencies = ["click"]\n'
            b"# ///\n"
            b"import numpy\n"
            b"# na\xefve\n"
        )
        result = pytester.runpytest("--pep723-check", "-q")
        result.assert_outcomes(failed=1)
        result.stdout.fnmatch_lines(["*numpy*"])

    def test_ini_path_outside_root_is_ignored(self, pytester):
        outside = _outside_dir(pytester, "ini")
        try:
            (outside / "bad.py").write_text(
                textwrap.dedent("""\
                    # /// script
                    # dependencies = ["click"]
                    # ///
                    import numpy
                """)
            )
            rel = Path(os.path.relpath(outside, pytester.path)).as_posix()
            pytester.makeini(
                textwrap.dedent(f"""\
                    [pytest]
                    pep723_paths =
                        {rel}
                """)
            )
            pytester.makepyfile(test_ok="def test_ok():\n    assert True\n")
            result = pytester.runpytest("--pep723-check", "-q")
            result.assert_outcomes(passed=1, failed=0)
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_outside_argument_nodeid_does_not_collide(self, pytester):
        """Same relative script paths must not share a pytest cache node id."""
        outside = _outside_dir(pytester, "nodeid")
        try:
            (pytester.path / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
            scripts = pytester.mkdir("scripts")
            (scripts / "app.py").write_text(
                textwrap.dedent("""\
                    # /// script
                    # dependencies = ["click"]
                    # ///
                    import click
                """)
            )
            (outside / "scripts").mkdir()
            (outside / "scripts" / "app.py").write_text(
                textwrap.dedent("""\
                    # /// script
                    # dependencies = ["click"]
                    # ///
                    import numpy
                """)
            )
            pytester.makepyfile(test_ok="def test_ok():\n    assert True\n")
            args = ["--pep723-check", "-q", str(pytester.path), str(outside)]
            first = pytester.runpytest(*args)
            first.assert_outcomes(passed=2, failed=1)
            rerun = pytester.runpytest("--lf", *args)
            rerun.assert_outcomes(passed=0, failed=1)
        finally:
            shutil.rmtree(outside, ignore_errors=True)
