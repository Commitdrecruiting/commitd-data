"""Build schools.json for the Commitd Baseball School Dashboard.

Usage: python3 tools/build_schools_json.py <library.xlsx> <output schools.json>

The .xlsx is an export of the "Commitd Roster Snapshot Tracker" Sheet
(tabs "School Library" and "Position Breakdown").
"""
import datetime
import json
import sys

import openpyxl

GROUPS = ["Pitcher", "Catcher", "Infield", "Outfield", "Utility"]


def txt(v):
    if v is None:
        return ""
    s = str(v).strip()
    return s[1:] if s.startswith("'") else s


def num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def day(v):
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime("%Y-%m-%d")
    return txt(v)[:10]


def main(src, out):
    wb = openpyxl.load_workbook(src, data_only=True)
    pos = {}
    for r in wb["Position Breakdown"].iter_rows(min_row=2, values_only=True):
        school, group = txt(r[1]), txt(r[2])
        if not school or group not in GROUPS:
            continue
        n, jrsr, ht, wt = num(r[3]), num(r[4]), num(r[5]), num(r[7])
        pos.setdefault(school, {})[group] = {
            "n": int(n or 0),
            "jrsr": int(jrsr or 0),
            "ht": round(ht, 1) if ht is not None else None,
            "wt": int(round(wt)) if wt is not None else None,
        }

    schools = []
    for r in wb["School Library"].iter_rows(min_row=2, values_only=True):
        name = txt(r[0])
        if not name:
            continue
        city = txt(r[3])
        state = city.rsplit(",", 1)[-1].strip() if "," in city else ""
        p = pos.get(name, {})
        fhs = num(r[5])
        schools.append({
            "school": name, "level": txt(r[1]), "conf": txt(r[2]),
            "city": city, "state": state,
            "total": int(num(r[4]) or 0),
            "fromHS": round(fhs, 4) if fhs is not None else None,
            "hc": txt(r[6]), "hcEmail": txt(r[7]),
            "rc": txt(r[8]), "rcEmail": txt(r[9]),
            "x": txt(r[10]), "ig": txt(r[11]),
            "season": txt(r[12]), "roster": txt(r[13]),
            "checked": day(r[14]), "notes": txt(r[15]),
            "pos": {g: p.get(g, {"n": 0, "jrsr": 0, "ht": None, "wt": None}) for g in GROUPS},
        })

    checked = [s["checked"] for s in schools if s["checked"]]
    data = {"updated": max(checked) if checked else "", "schools": schools}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(schools)} schools, updated {data['updated']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
