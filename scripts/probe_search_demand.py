#!/usr/bin/env python3
"""Read-only search-demand probe for Libra topics (Google Keyword Planner, Spanish-speaking markets).

Asks Google Ads KeywordPlanIdeaService for keyword ideas around seed phrases per live book and writes the
monthly volumes to data/search_demand/<lang>-<date>.json. No campaign, budget or account setting is touched.
Run by hand:  /root/toeic-sale/.venv-ads/bin/python scripts/probe_search_demand.py [--lang fr]
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "search_demand"
LANGUAGE_ES = "languageConstants/1003"
GEOS = {"ES": 2724, "MX": 2484, "US": 2840, "AR": 2032, "CO": 2170, "CL": 2152, "PE": 2604}
SEEDS = {
    "entregas-de-trabajo-es": [
        "correo para enviar un documento", "correo para pedir aprobación", "correo para entregar un trabajo",
        "ejemplo de correo formal para enviar documentos", "cómo redactar un correo formal",
        "plantilla de correo profesional", "correo para solicitar revisión de documento", "acta de entrega de trabajo",
        "ejemplo de correo para enviar un informe", "cómo enviar un trabajo por correo",
        "correo para enviar cotización", "correo de entrega de proyecto", "ejemplo de correo laboral",
    ],
    "adhd-adults-workbook-es": [
        "tdah en adultos", "tdah adultos ejercicios", "cómo organizarse con tdah", "rutinas para adultos con tdah",
        "planificador tdah", "tdah adultos procrastinación", "cuaderno de ejercicios tdah adultos",
        "técnicas para tdah en adultos", "tdah adultos organización", "lista de tareas tdah",
        "cómo concentrarse con tdah", "tdah y desorden en casa", "tdah olvidos adultos", "estrategias tdah adultos",
    ],
    "beginner-watercolor-spanish": [
        "acuarela para principiantes", "ejercicios de acuarela", "cómo pintar con acuarela",
        "técnicas de acuarela", "acuarela paso a paso", "materiales de acuarela para principiantes",
    ],
}


# French-speaking markets (added 20 Dec 2026 for the French smartphone guide).
LANGUAGE_FR = "languageConstants/1002"
GEOS_FR = {"FR": 2250, "BE": 2056, "CH": 2756, "CA": 2124}
SEEDS_FR = {
    "senior-smartphone-french": [
        "smartphone pour seniors", "apprendre à utiliser un smartphone", "utiliser un smartphone",
        "guide smartphone senior", "smartphone pour les nuls", "comment utiliser whatsapp",
        "apprendre à se servir d'un smartphone", "livre smartphone senior", "smartphone débutant",
        "comment utiliser un téléphone portable", "tutoriel smartphone",
    ],
}
LANGS = {"es": (LANGUAGE_ES, GEOS, SEEDS), "fr": (LANGUAGE_FR, GEOS_FR, SEEDS_FR)}


def main() -> int:
    lang = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else "es"
    language, geos, seeds_by_book = LANGS[lang]
    sys.path.insert(0, "/root/toeic-sale")
    import ads_api  # type: ignore

    client, cid = ads_api.client()
    svc = client.get_service("KeywordPlanIdeaService")
    result = {"generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
              "source": "Google Ads KeywordPlanIdeaService.GenerateKeywordIdeas", "language": lang,
              "geos": sorted(geos), "note": "avg monthly searches summed over the listed countries", "books": {}}
    for book, seeds in seeds_by_book.items():
        req = client.get_type("GenerateKeywordIdeasRequest")
        req.customer_id = str(cid).replace("-", "")
        req.language = language
        for geo in geos.values():
            req.geo_target_constants.append(f"geoTargetConstants/{geo}")
        req.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
        req.keyword_seed.keywords.extend(seeds)
        rows = []
        for idea in svc.generate_keyword_ideas(request=req):
            m = idea.keyword_idea_metrics
            rows.append({"query": idea.text, "avg_monthly_searches": int(m.avg_monthly_searches or 0),
                         "competition": m.competition.name if m.competition else None,
                         "competition_index": int(m.competition_index or 0)})
        rows.sort(key=lambda r: -r["avg_monthly_searches"])
        result["books"][book] = {"seeds": seeds, "ideas": rows, "ideas_total": len(rows)}
        print(book, len(rows), "ideas")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{lang}-{dt.date.today():%Y%m%d}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
