#!/usr/bin/env python3
"""Fail if the ansible-core pins diverge from common-requirements.txt."""
import re
import sys
from pathlib import Path

REFERENCE = Path("common-requirements.txt")
PIN = re.compile(r"^\s*-?\s*ansible-core==(\S+)\s*$", re.MULTILINE)
PINNED_FILES = (
    Path("test-requirements.txt"),
    Path("docs/doc-requirements.txt"),
    Path(".pre-commit-config.yaml"),
)
CI_SETUP_DEFAULTS = Path("roles/ci_setup/defaults/main.yml")
CI_SETUP_VERSION = re.compile(
    r"^cifmw_ci_setup_ansible_core_version:\s*[\"']?([^\"'\s]+)", re.MULTILINE
)


def versions(path, pattern):
    return pattern.findall(path.read_text())


def main():
    reference = versions(REFERENCE, PIN)
    if len(reference) != 1:
        print(f"{REFERENCE}: expected one ansible-core pin, found {reference}")
        return 1

    expected = reference[0]
    errors = []
    checks = [(path, PIN) for path in PINNED_FILES]
    checks.append((CI_SETUP_DEFAULTS, CI_SETUP_VERSION))
    for path, pattern in checks:
        found = versions(path, pattern)
        if found != [expected]:
            errors.append(f"{path}: found {found or 'no pin'}, expected {expected}")

    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
