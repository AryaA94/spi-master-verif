"""Unit tests for scripts/check_results.py (plain pytest, no simulator)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import check_results  # noqa: E402

PASS_CASE = '<testcase name="a"/>'
FAIL_CASE = '<testcase name="b"><failure message="x"/></testcase>'
ERROR_CASE = '<testcase name="c"><error message="y"/></testcase>'


def write_xml(tmp_path, *cases):
    path = tmp_path / "results.xml"
    path.write_text(f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>")
    return str(path)


def test_all_pass_exits_zero(tmp_path):
    assert check_results.main(["x", write_xml(tmp_path, PASS_CASE, PASS_CASE)]) == 0


def test_failure_exits_one(tmp_path):
    assert check_results.main(["x", write_xml(tmp_path, PASS_CASE, FAIL_CASE)]) == 1


def test_error_counts_as_failure(tmp_path):
    assert check_results.count_results(write_xml(tmp_path, ERROR_CASE)) == (1, 1)


def test_no_tests_exits_two(tmp_path):
    assert check_results.main(["x", write_xml(tmp_path)]) == 2


def test_missing_file_exits_two(tmp_path):
    assert check_results.main(["x", str(tmp_path / "nope.xml")]) == 2


def test_multiple_files_summed(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    ok = write_xml(a, PASS_CASE)
    bad = write_xml(b, FAIL_CASE)
    assert check_results.main(["x", ok, ok]) == 0
    assert check_results.main(["x", ok, bad]) == 1
