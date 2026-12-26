"""Resume uno o más resultados de backtest.py en la tabla que usa el README.

Uso: python tools/backtest_report.py res1.json [res2.json ...]
"""

import json
import statistics
import sys


def pct(values):
    return f"{100 * sum(values) / len(values):.0f} %" if values else "-"


def summary(results):
    get = lambda k: [v for r in results for v in r.get(k, [])]  # noqa: E731
    out = {}
    for key, name in (("llegada_r30", "radio 30 km"), ("llegada_r50", "radio 50 km"), ("llegada_viene", "viene hacia casa")):
        lead = get(key)
        hit = [x for x in lead if x > 0]
        out[name] = {
            "llegadas": len(lead),
            "avisó antes": pct([x > 0 for x in lead]),
            "10 min o más antes": pct([x >= 10 for x in lead]),
            "anticipación mediana": f"{statistics.median(hit):.0f} min" if hit else "-",
        }
    err = get("error_llegada")
    out["llegada estimada"] = {
        "casos": len(err),
        "dentro de ±10 min": pct([abs(e) <= 10 for e in err]),
        "error mediano": f"{statistics.median(abs(e) for e in err):.0f} min" if err else "-",
        "llega antes de lo anunciado": pct([e < 0 for e in err]),
    }
    near = get("viene_cerca")
    out["avisos viene hacia casa"] = {
        "avisos": len(near),
        "no pasó ni a 10 km": pct([not v for v in near]),
        "no llegó a 3 km": pct([not v for v in get("viene_llego")]),
        "repetidos": pct(get("viene_repetido")),
        "por ecos de los cerros": sum(get("viene_en_cerros")),
    }
    return out


if __name__ == "__main__":
    results = [r for f in sys.argv[1:] for r in json.load(open(f))]
    groups = {
        "Lugares sin ecos de los cerros cerca": [r for r in results if not r.get("zona_cerros")],
        "Lugares con ecos de los cerros a menos de 10 km": [r for r in results if r.get("zona_cerros")],
    }
    for title, group in groups.items():
        print(f"\n### {title}: {len(group)} lugares")
        for block, values in summary(group).items():
            print(f"\n{block}")
            for k, v in values.items():
                print(f"  {k}: {v}")
