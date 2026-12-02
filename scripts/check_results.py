#!/usr/bin/env python3
"""Exit non-zero if any cocotb results.xml contains a failed or errored test.

Why this exists: with cocotb 1.9, `make` returns exit code 0 even when tests
fail (verified in M0). CI needs a non-zero code to turn red, so we read the
JUnit-style results files that cocotb writes and decide ourselves.

Usage: check_results.py FILE [FILE ...]
"""

import sys
import xml.etree.ElementTree as ET


def count_results(path):
    """Return (total, failed) test counts from a cocotb results.xml file."""
    root = ET.parse(path).getroot()
    total = failed = 0
    for case in root.iter("testcase"):
        total += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed += 1
    return total, failed


def main(argv):
    paths = argv[1:] or ["results.xml"]
    total = failed = 0
    for path in paths:
        try:
            t, f = count_results(path)
        except (OSError, ET.ParseError) as exc:
            print(f"check_results: cannot read {path}: {exc}")
            return 2
        print(f"check_results: {path}: {t - f}/{t} passed")
        total += t
        failed += f
    if total == 0:
        print("check_results: no tests found")
        return 2
    print(f"check_results: TOTAL {total - failed}/{total} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
