#!/usr/bin/env python3
"""Collect Libra Search Console evidence and send the owner one Day-7 checkpoint."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libra_search_console import collect_page_performance, collect_search_console, recommendation_for
from organic_search import load_search_portfolio
from scripts.search_organic_report import build_report

SITE = "https://newton-winai-klinprasom.incomeinclick.in.th/libra/"
SITEMAP = f"{SITE}sitemap.xml"
RELEASE_DATE = date(2026, 10, 30)
MEASUREMENT_END = date(2026, 11, 5)
CHECKPOINT_DATE = date(2026, 11, 8)


def load_state(state_path: Path) -> dict:
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return state if isinstance(state, dict) else {}


def _write_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_path.with_name(f".{state_path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, state_path)


@contextmanager
def exclusive_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield


def checkpoint_due(today: date, target: date, state_path: Path) -> bool:
    if today < target:
        return False
    checkpoint = load_state(state_path).get("checkpoint") or {}
    return checkpoint.get("state") not in {"SENDING", "SENT", "DELIVERY_UNCERTAIN"}


def rolling_window(as_of: date) -> tuple[date, date]:
    """Return the latest 28-day window likely to be final in Search Console."""
    end = as_of - timedelta(days=3)
    return end - timedelta(days=27), end


def weekly_collection_due(state: dict, as_of: date) -> bool:
    raw = (state.get("rolling") or {}).get("last_final_on")
    if not raw:
        metrics = state.get("metrics") or {}
        if metrics.get("state") == "FINAL":
            raw = metrics.get("observed_on")
    if not raw:
        return True
    try:
        last_final = date.fromisoformat(raw)
    except (TypeError, ValueError):
        return True
    return as_of >= last_final + timedelta(days=7)


def claim_delivery(state_path: Path, target: date, digest: str) -> None:
    state = load_state(state_path)
    state["schema"] = "libra-search-checkpoint/2"
    state["checkpoint"] = {
        "state": "SENDING",
        "for": target.isoformat(),
        "report_digest": digest,
    }
    _write_state(state_path, state)


def mark_delivery(state_path: Path, delivery_state: str) -> None:
    if delivery_state not in {"SENT", "DELIVERY_UNCERTAIN"}:
        raise ValueError("unsupported delivery state")
    state = load_state(state_path)
    checkpoint = state.get("checkpoint")
    if not isinstance(checkpoint, dict):
        raise ValueError("delivery was not claimed")
    checkpoint["state"] = delivery_state
    _write_state(state_path, state)


def _client(credentials_path: Path, *, read_only: bool = False):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    scope = "webmasters.readonly" if read_only else "webmasters"
    credentials = service_account.Credentials.from_service_account_file(
        str(credentials_path), scopes=[f"https://www.googleapis.com/auth/{scope}"],
    )
    return build("searchconsole", "v1", credentials=credentials, cache_discovery=False)


def collect_live(
    credentials_path: Path,
    *,
    today: date,
    state_path: Path,
    start: date = RELEASE_DATE,
    end: date = MEASUREMENT_END,
    query_metrics: bool | None = None,
    ensure_sitemap: bool = True,
    inspect_url: str | None = None,
    site: str = SITE,
) -> dict:
    if not credentials_path.exists():
        return {"status": "UNKNOWN", "reason": "credentials_missing", "property": site}
    try:
        state = load_state(state_path)
        submission = state.setdefault("sitemap", {})

        def claim_submission():
            submission["state"] = "ATTEMPTED"
            submission["attempted_on"] = today.isoformat()
            _write_state(state_path, state)

        client = _client(credentials_path, read_only=not ensure_sitemap)
        result = collect_search_console(
            client, site, f"{site}sitemap.xml",
            start=start,
            end=end,
            ensure_sitemap=ensure_sitemap,
            submission_state=submission,
            before_submit=claim_submission,
            query_metrics=today >= CHECKPOINT_DATE if query_metrics is None else query_metrics,
        )
        if inspect_url and result.get("status") == "CONNECTED":
            try:
                response = client.urlInspection().index().inspect(body={
                    "inspectionUrl": inspect_url, "siteUrl": site, "languageCode": "en-US",
                }).execute()
                index = response.get("inspectionResult", {}).get("indexStatusResult", {})
                result["page_index"] = {
                    "url": inspect_url,
                    "verdict": index.get("verdict", "UNKNOWN"),
                    "coverage": index.get("coverageState"),
                }
            except Exception:
                result["page_index"] = {"url": inspect_url, "verdict": "UNKNOWN"}
            if site != SITE and isinstance((result.get("metrics") or {}).get("impressions"), int):
                try:
                    result["page_performance"] = collect_page_performance(client, site, inspect_url, start, end)
                except Exception as error:
                    result["page_performance"] = {"url": inspect_url, "status": "UNKNOWN",
                                                  "error_class": error.__class__.__name__}
        if result.get("sitemap") == "SUBMITTED":
            submission["state"] = "SUBMITTED"
            submission["submitted_on"] = today.isoformat()
            _write_state(state_path, state)
        elif result.get("sitemap") == "PRESENT":
            submission["state"] = "CONFIRMED"
            submission["confirmed_on"] = today.isoformat()
            _write_state(state_path, state)
        return result
    except Exception as error:
        return {
            "status": "UNKNOWN",
            "reason": "provider_error",
            "error_class": error.__class__.__name__,
            "property": site,
        }


def _append_snapshot(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _record_metrics_state(state_path: Path, gsc: dict, observed_on: date) -> None:
    state = load_state(state_path)
    metrics = gsc.get("metrics") if gsc.get("status") == "CONNECTED" else None
    if isinstance(metrics, dict) and isinstance(metrics.get("impressions"), int):
        state["metrics"] = {
            "state": "FINAL",
            "observed_on": observed_on.isoformat(),
            "window": gsc.get("window"),
            "values": metrics,
        }
    else:
        state["metrics"] = {
            "state": (metrics or {}).get("status", "WAITING_FOR_CONNECTION")
            if isinstance(metrics, dict) else "WAITING_FOR_CONNECTION",
            "observed_on": observed_on.isoformat(),
        }
    _write_state(state_path, state)


def _record_rolling_state(state_path: Path, gsc: dict, observed_on: date) -> bool:
    """Persist only final rolling evidence, preserving the last good state otherwise."""
    metrics = gsc.get("metrics") if gsc.get("status") == "CONNECTED" else None
    if not isinstance(metrics, dict) or not isinstance(metrics.get("impressions"), int):
        return False
    state = load_state(state_path)
    state["schema"] = "libra-search-checkpoint/3"
    state["rolling"] = {
        "state": "FINAL",
        "last_final_on": observed_on.isoformat(),
        "window": gsc.get("window"),
        "values": metrics,
        "launch_index_url": (gsc.get("page_index") or {}).get("url"),
    }
    _write_state(state_path, state)
    return True


def _message(report: dict, gsc: dict, recommendation: str) -> str:
    metrics = gsc.get("metrics") or {}
    impressions = metrics.get("impressions")
    clicks = metrics.get("clicks")
    traffic = report["traffic"]
    show = lambda value: "UNKNOWN" if value is None else value
    return "\n".join([
        "🔎 Libra organic — checkpoint 7 วัน",
        f"Search Console: {gsc.get('status', 'UNKNOWN')}",
        f"Impressions / clicks: {show(impressions)} / {show(clicks)}",
        f"Qualified views / Amazon outbound: {show(traffic.get('qualified_views'))} / {show(traffic.get('amazon_outbound'))}",
        f"KDP ล่าสุด: USD {show(report['goal'].get('latest_royalties_usd'))}",
        f"คำแนะนำถัดไป: {recommendation}",
        "หมายเหตุ: Search Console อาจหน่วงข้อมูล และยังไม่ใช่หลักฐาน purchase attribution",
    ])


def _weekly_message(report: dict, gsc: dict, recommendation: str) -> str:
    metrics = gsc.get("metrics") or {}
    traffic = report["traffic"]
    show = lambda value: "UNKNOWN" if value is None else value
    window = gsc.get("window") or {}
    return "\n".join([
        "🔎 Libra organic — รายงาน Search Console รายสัปดาห์",
        f"ช่วงข้อมูล: {show(window.get('start'))} ถึง {show(window.get('end'))}",
        f"Impressions / clicks: {show(metrics.get('impressions'))} / {show(metrics.get('clicks'))}",
        f"CTR / position: {show(metrics.get('ctr'))} / {show(metrics.get('position'))}",
        f"Qualified requests / Amazon outbound: {show(traffic.get('qualified_views'))} / {show(traffic.get('amazon_outbound'))}",
        f"KDP ล่าสุด: USD {show(report['goal'].get('latest_royalties_usd'))}",
        f"คำแนะนำถัดไป: {recommendation}",
        "หมายเหตุ: requests ไม่ใช่คนไม่ซ้ำ และ Search Console ไม่ใช่ purchase attribution",
    ])


def _record_weekly_delivery(state_path: Path, observed_on: date, delivery_state: str, digest: str) -> None:
    state = load_state(state_path)
    rolling = state.get("rolling")
    if not isinstance(rolling, dict):
        raise ValueError("rolling evidence was not recorded")
    rolling["notification"] = {
        "state": delivery_state,
        "for": observed_on.isoformat(),
        "report_digest": digest,
    }
    _write_state(state_path, state)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--credentials", type=Path, default=Path(os.environ.get(
        "LIBRA_SEARCH_CONSOLE_CREDENTIALS", "/root/.config/duduang19/search-console.json"
    )))
    parser.add_argument("--ledger", type=Path, default=ROOT / "data/libra-business.db")
    parser.add_argument("--portfolio", type=Path, default=ROOT / "data/search_portfolio.json")
    parser.add_argument("--snapshots", type=Path, default=ROOT / "data/search_console_snapshots.jsonl")
    parser.add_argument("--state", type=Path, default=ROOT / "data/search_console_checkpoint_state.json")
    parser.add_argument("--lock", type=Path, default=ROOT / "data/.search-console-monitor.lock")
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--rolling-read-only", action="store_true",
                        help="collect finalized weekly metrics without sitemap submission or messages")
    args = parser.parse_args(argv)
    if args.rolling_read_only and args.send:
        parser.error("--rolling-read-only cannot send the historical experiment notification")

    if args.as_of < RELEASE_DATE:
        print(json.dumps({"status": "NOOP", "as_of": args.as_of.isoformat()}))
        return 0

    with exclusive_lock(args.lock):
        state = load_state(args.state)
        sitemap_done = (state.get("sitemap") or {}).get("state") in {"SUBMITTED", "CONFIRMED"}
        checkpoint_done = (state.get("checkpoint") or {}).get("state") in {
            "SENDING", "SENT", "DELIVERY_UNCERTAIN",
        }
        metrics_done = (state.get("metrics") or {}).get("state") == "FINAL"
        rolling_mode = args.rolling_read_only or (sitemap_done and checkpoint_done and metrics_done)
        launch_url = None
        collection_options = {}
        if args.rolling_read_only:
            launch_article = json.loads((ROOT / "data/kdp_goal.json").read_text())["launch_article"]
            portfolio = load_search_portfolio(args.portfolio)
            site = portfolio.get("search_console_site", SITE)
            launch_base = portfolio["public_site_base"].rstrip("/") + "/libra/" if site != SITE else SITE
            launch_url = f"{launch_base}growth/articles/{launch_article}"
            collection_options = {"ensure_sitemap": False, "inspect_url": launch_url}
            if site != SITE:
                collection_options["site"] = site
        new_page = launch_url and launch_url != (state.get("rolling") or {}).get("launch_index_url")
        if rolling_mode and not new_page and not weekly_collection_due(state, args.as_of):
            print(json.dumps({"status": "NOOP", "reason": "weekly_not_due"}))
            return 0

        start, end = rolling_window(args.as_of) if rolling_mode else (RELEASE_DATE, MEASUREMENT_END)
        gsc = collect_live(
            args.credentials,
            today=args.as_of,
            state_path=args.state,
            start=start,
            end=end,
            query_metrics=True if rolling_mode else None,
            **collection_options,
        )
        rolling_final = _record_rolling_state(args.state, gsc, args.as_of) if rolling_mode else False
        if not rolling_mode:
            _record_metrics_state(args.state, gsc, args.as_of)
        report = build_report(
            args.ledger, args.portfolio, as_of=args.as_of, snapshots_path=args.snapshots,
        )
        recommendation = recommendation_for(gsc, report["traffic"])
        snapshot = {
            "schema": "libra-search-console-snapshot/2",
            "observed_on": args.as_of.isoformat(),
            "collection": "rolling_28_day" if rolling_mode else "day7",
            "search_console": gsc,
            "traffic": report["traffic"],
            "goal": report["goal"],
            "freshness": {
                "observed_on": args.as_of.isoformat(),
                "search_console_final": rolling_final or (
                    isinstance(gsc.get("metrics"), dict)
                    and isinstance(gsc["metrics"].get("impressions"), int)
                ),
            },
            "recommendation": recommendation,
        }
        _append_snapshot(args.snapshots, snapshot)
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))

        if args.send and checkpoint_due(args.as_of, CHECKPOINT_DATE, args.state):
            from scripts.organic_experiment_report import send_telegram

            message = _message(report, gsc, recommendation)
            digest = hashlib.sha256(message.encode("utf-8")).hexdigest()
            claim_delivery(args.state, CHECKPOINT_DATE, digest)
            try:
                sent = send_telegram(message)
            except Exception:
                sent = False
            mark_delivery(args.state, "SENT" if sent else "DELIVERY_UNCERTAIN")
            if not sent:
                return 1
        elif args.send and rolling_mode and rolling_final:
            from scripts.organic_experiment_report import send_telegram

            message = _weekly_message(report, gsc, recommendation)
            digest = hashlib.sha256(message.encode("utf-8")).hexdigest()
            _record_weekly_delivery(args.state, args.as_of, "SENDING", digest)
            try:
                sent = send_telegram(message)
            except Exception:
                sent = False
            _record_weekly_delivery(
                args.state, args.as_of, "SENT" if sent else "DELIVERY_UNCERTAIN", digest,
            )
            if not sent:
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
