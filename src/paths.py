"""Tool layout: code in src/, data (results, demos, maps, cache, settings) in the root."""
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent


def to_root():
    """Data paths are relative to the root; entry points call this first.
    File arguments given relative to the caller's folder are made absolute before the switch."""
    sys.argv[1:] = [str(Path(a).resolve()) if not a.startswith("-") and Path(a).exists() else a for a in sys.argv[1:]]
    os.chdir(ROOT)
