#!/usr/bin/env python3
"""Read-only search-demand probe for one candidate topic (same source and markets as probe_search_demand.py).

    /root/toeic-sale/.venv-ads/bin/python scripts/probe_search_demand_topic.py NAME "seed 1" "seed 2" ...
Writes data/search_demand/es-<NAME>-<date>.json. No campaign, budget or account setting is touched.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from probe_search_demand import GEOS, LANGUAGE_ES, OUT_DIR


def main() -> int:
    name, seeds = sys.argv[1], sys.argv[2:]
    if not name.replace("-", "").isalnum() or not seeds:
        print(__doc__)
        return 2
    sys.path.insert(0, "/root/toeic-sale")
    import ads_api  # type: ignore

    client, cid = ads_api.client()
    svc = client.get_service("KeywordPlanIdeaService")
    req = client.get_type("GenerateKeywordIdeasRequest")
    req.customer_id = str(cid).replace("-", "")
    req.language = LANGUAGE_ES
    for geo in GEOS.values():
        req.geo_target_constants.append(f"geoTargetConstants/{geo}")
    req.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
    req.keyword_seed.keywords.extend(seeds)
    rows = []
    for idea in svc.generate_keyword_ideas(request=req):
        m = idea.keyword_idea_metrics
        rows.append({"query": idea.text, "avg_monthly_searches": int(m.avg_monthly_searches or 0),
                     "competition": m.competition.name if m.competition else None})
    rows.sort(key=lambda r: -r["avg_monthly_searches"])
    result = {"generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
              "source": "Google Ads KeywordPlanIdeaService.GenerateKeywordIdeas", "language": "es",
              "geos": sorted(GEOS), "note": "avg monthly searches summed over the listed countries",
              "seeds": seeds, "ideas": rows, "ideas_total": len(rows)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"es-{name}-{dt.date.today():%Y%m%d}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out, len(rows), "ideas")
    for r in rows[:40]:
        print(r["avg_monthly_searches"], r["query"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
