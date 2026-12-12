"""Spam payoff line: new fields, old reports without them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from report_html import spam_note  # noqa: E402


def test_spam_note():
    ef = dict(unspotted=235, unspotted_share=.62, unspotted_hits=28)
    assert "still did damage" in spam_note(ef)
    s = spam_note(dict(ef, unspotted_damage=873.0, unspotted_kills=5))
    assert "Paid off" in s and "873" in s and "5</b> kills" in s
    assert "Paid off" not in spam_note(dict(ef, unspotted_damage=20.0, unspotted_kills=0))
