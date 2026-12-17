import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import adhd_series_live_watch as w

SNAP = {"date": "2026-12-09", "mtd_orders": 1, "mtd_kenp": 73,
        "mtd_royalties": 0.5, "delta_units": 1, "delta_kenp": 66}


def test_old_month_counts_as_zero():
    assert w.current_numbers(SNAP, date(2027, 1, 9)) == (0, 0, 0, 0, 0)


def test_same_month_keeps_total_but_not_old_movement():
    assert w.current_numbers(SNAP, date(2026, 12, 17)) == (1, 73, 0.5, 0, 0)


def test_today_counts_movement_and_never_negative():
    assert w.current_numbers(SNAP, date(2026, 12, 9)) == (1, 73, 0.5, 1, 66)
    assert w.current_numbers({**SNAP, "delta_kenp": -27}, date(2026, 12, 9))[4] == 0


def test_digest_text(monkeypatch, tmp_path):
    class Monday(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 21)
    snaps = {"adhd-self-help-adults-es": {"date": "2026-08-07", "mtd_kenp": 97, "delta_kenp": -95},
             "adhd-adults-focus-work-relationships-es": SNAP}
    sent = []
    monkeypatch.setattr(w, "date", Monday)
    monkeypatch.setattr(w, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(w, "latest_snap", lambda s: snaps.get(s, {}))
    monkeypatch.setattr(w, "roster_status", lambda: {s: "BLOCKED" if "self-help" in s else "LIVE" for s in w.BOOKS})
    monkeypatch.setattr(w, "tg", sent.append)
    w.main()
    print(sent[0])
    assert "73 KU" in sent[0] and "97" not in sent[0]
    assert "2 ส.ค. 2026" in sent[0] and "Free Promo" not in sent[0]
