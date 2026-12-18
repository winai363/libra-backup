#!/usr/bin/env python3
"""Generate the current Libra KDP goal report on the existing daily schedule."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import distribution_report  # noqa: E402
import kdp_goal_report  # noqa: E402


def main(send: bool = False) -> int:
    report = kdp_goal_report.build_report()
    kdp_goal_report.write_report(report)
    message = kdp_goal_report.render_report(report)
    print(message)
    sent = not send or distribution_report.send_telegram(message)
    # Keep the legacy HTML/JSON consumers refreshed from their original source.
    distribution_report.main(send=False)
    return 0 if sent else 1


if __name__ == "__main__":
    raise SystemExit(main(send="--send" in sys.argv))
