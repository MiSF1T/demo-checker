"""Tests never touch the network: no icon downloads, no Steam profile lookups."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import progress  # noqa: E402
import report_html  # noqa: E402

report_html.ICON_DOWNLOAD = False
progress.OFFLINE = True
