#!/usr/bin/env python3
"""Resolve the Ghidra headless launcher.

Ghidra versions are installed side by side in this project, so the scripts must
not hardcode one. Preference order:

  1. $GHIDRA_HOME/support/analyzeHeadless.bat   (a Ghidra install directory)
  2. $GHIDRA_HEADLESS                            (a launcher path)
  3. the project default                          (12.1.4 at the path below)

Set GHIDRA_HOME when migrating to a new release; nothing else changes.
"""
import os

DEFAULT = r"D:\Program Files\OpenCode\ghidra\support\analyzeHeadless.bat"


def analyze_headless():
    home = os.environ.get("GHIDRA_HOME")
    if home:
        p = os.path.join(home, "support", "analyzeHeadless.bat")
        if os.path.isfile(p):
            return p
    p = os.environ.get("GHIDRA_HEADLESS")
    if p and os.path.isfile(p):
        return p
    return DEFAULT


def ghidra_version(launcher=None):
    """Best-effort version string from the install's application.properties."""
    launcher = launcher or analyze_headless()
    root = os.path.dirname(os.path.dirname(launcher))
    props = os.path.join(root, "Ghidra", "application.properties")
    try:
        for line in open(props, encoding="utf-8", errors="replace"):
            if line.startswith("application.version="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return "(unknown)"


if __name__ == "__main__":
    print(analyze_headless())
    print(ghidra_version())
