#!/usr/bin/env python3
"""Exit non-zero if a cocotb results.xml contains any failed or errored test.

Why this exists: with cocotb 1.9, `make` returns exit code 0 even when tests
fail (verified in M0). CI needs a non-zero code to turn red, so we read the
JUnit-style results.xml that cocotb writes and decide ourselves.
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
    path = argv[1] if len(argv) > 1 else "results.xml"
    try:
        total, failed = count_results(path)
    except (OSError, ET.ParseError) as exc:
        print(f"check_results: cannot read {path}: {exc}")
        return 2
    if total == 0:
        print(f"check_results: no tests found in {path}")
        return 2
    print(f"check_results: {total - failed}/{total} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
