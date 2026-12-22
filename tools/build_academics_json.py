"""Build academics.json for the Commitd Academics & Cost Dashboard.

Usage: SCORECARD_KEY=<api.data.gov key> python3 tools/build_academics_json.py

Reads (all in the repository root):
  schools.json             the school list (same schools as the Baseball School Dashboard)
  academics_ids.json       school name -> federal school ID (UNITID); new schools are looked up and added
  academics_research.json  school name -> GPA rule, application window, FAFSA/aid deadline, admissions page
Writes:
  academics.json           what the course dashboard reads
  academics_review.txt     schools whose federal ID was matched automatically and should be checked

Costs, acceptance rate and test scores come from the U.S. Department of Education's
College Scorecard API. Full price = tuition and fees + room and board + books + other
costs, all from the same year.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

API = "https://api.data.gov/ed/collegescorecard/v1/schools.json"
KEY = os.environ.get("SCORECARD_KEY", "").strip()
if not KEY:
    sys.exit("SCORECARD_KEY is not set")

FIELDS = [
    "id", "school.name", "school.ownership", "school.school_url", "school.price_calculator_url",
    "latest.cost.tuition.in_state", "latest.cost.tuition.out_of_state",
    "latest.cost.roomboard.oncampus", "latest.cost.booksupply", "latest.cost.otherexpense.oncampus",
    "latest.cost.avg_net_price.public", "latest.cost.avg_net_price.private",
    "latest.admissions.admission_rate.overall",
    "latest.admissions.sat_scores.25th_percentile.critical_reading",
    "latest.admissions.sat_scores.75th_percentile.critical_reading",
    "latest.admissions.sat_scores.25th_percentile.math",
    "latest.admissions.sat_scores.75th_percentile.math",
    "latest.admissions.act_scores.25th_percentile.cumulative",
    "latest.admissions.act_scores.75th_percentile.cumulative",
    "latest.admissions.test_requirements",
]
TEST = {1: "Required", 2: "Recommended", 3: "Not considered", 5: "Test-optional"}
ELIG = {
    "D1": "NCAA D1: 2.3 core-course GPA in 16 approved core courses",
    "D2": "NCAA D2: 2.2 core-course GPA in 16 approved core courses",
    "D3": "NCAA D3: No NCAA GPA rule. The school\u2019s own admission standards apply",
    "NAIA": "NAIA: 2.3 GPA, or 2.0 plus a qualifying test score or top-half class rank",
    "JUCO": "NJCAA: Graduate from high school (or equivalent). Check NJCAA rules for your sport",
}
SOON = "Coming soon. Check the school site for now"


def get(params):
    params = dict(params, api_key=KEY)
    url = API + "?" + urllib.parse.urlencode(params, safe=",")
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def words(s):
    s = s.lower().replace("&", "and").replace("saint ", "st ").replace("st. ", "st ")
    return set(re.findall(r"[a-z]+", s)) - {"the", "of", "at", "in", "and", "main", "campus"}


def find_id(name, state, level):
    """Look up a new school's federal ID by name and state. Returns (id, matched name)."""
    pred = "2" if level == "JUCO" else "3"
    j = get({"school.name": name, "school.state": state, "school.operating": "1",
             "school.degrees_awarded.predominant": pred, "fields": "id,school.name", "per_page": "20"})
    best, score = None, 0.0
    w = words(name)
    for r in j.get("results", []):
        rw = words(r["school.name"])
        s = len(w & rw) / max(len(w | rw), 1)
        if s > score:
            best, score = r, s
    if best and score >= 0.5:
        return best["id"], best["school.name"]
    return None, None


def main():
    schools = json.load(open("schools.json"))["schools"]
    ids = json.load(open("academics_ids.json"))
    research = json.load(open("academics_research.json"))
    review = []

    for s in schools:
        if s["school"] not in ids:
            fid, matched = find_id(s["school"], s["state"], s["level"])
            if fid:
                ids[s["school"]] = fid
                review.append(f"{s['school']} ({s['state']}) -> {fid} {matched}")
            else:
                review.append(f"{s['school']} ({s['state']}) -> NOT FOUND, add its ID to academics_ids.json")

    wanted = sorted({ids[s["school"]] for s in schools if s["school"] in ids})
    fed = {}
    for i in range(0, len(wanted), 50):
        chunk = ",".join(str(x) for x in wanted[i:i + 50])
        j = get({"id": chunk, "per_page": "100", "fields": ",".join(FIELDS)})
        for r in j.get("results", []):
            fed[r["id"]] = r

    rows = []
    for s in schools:
        name = s["school"]
        f = fed.get(ids.get(name))
        if not f:
            continue
        g = lambda k: f.get(k)
        pub = g("school.ownership") == 1
        tin, tout = g("latest.cost.tuition.in_state"), g("latest.cost.tuition.out_of_state")
        rb, bk, ot = g("latest.cost.roomboard.oncampus"), g("latest.cost.booksupply"), g("latest.cost.otherexpense.oncampus")
        extra = (rb or 0) + (bk or 0) + (ot or 0)
        e25, e75 = g("latest.admissions.sat_scores.25th_percentile.critical_reading"), g("latest.admissions.sat_scores.75th_percentile.critical_reading")
        m25, m75 = g("latest.admissions.sat_scores.25th_percentile.math"), g("latest.admissions.sat_scores.75th_percentile.math")
        a25, a75 = g("latest.admissions.act_scores.25th_percentile.cumulative"), g("latest.admissions.act_scores.75th_percentile.cumulative")
        adm = g("latest.admissions.admission_rate.overall")
        url = (g("school.school_url") or "").replace("https://", "").replace("http://", "").strip("/")
        npc = g("school.price_calculator_url")
        if npc and not npc.startswith("http"):
            npc = "https://" + npc
        rs = research.get(name, {})
        rows.append(dict(
            n=name, lv=s["level"], conf=s.get("conf", ""), city=s.get("city", ""), st=s["state"],
            pub=pub, tin=tin, tout=tout, rb=rb,
            net=g("latest.cost.avg_net_price.public") if pub else g("latest.cost.avg_net_price.private"),
            adm=round(adm * 100) if adm is not None else None,
            test=rs.get("test") or TEST.get(g("latest.admissions.test_requirements"), "Check the school site"),
            sat=f"{e25 + m25}\u2013{e75 + m75}" if None not in (e25, e75, m25, m75) else None,
            act=f"{int(a25)}\u2013{int(a75)}" if None not in (a25, a75) else None,
            gpa=rs.get("gpa", SOON), app=rs.get("app", SOON), aid=rs.get("aid", SOON),
            src=rs.get("src"), url="https://" + url if url else None, npc=npc,
            elig=ELIG.get(s["level"], ""), done=name in research, checked=rs.get("checked"),
            coa=(tin + extra) if tin else None,
            coa_out=(tout + extra) if pub and tout and tout != tin else None,
            other=(bk or 0) + (ot or 0),
        ))

    rows.sort(key=lambda r: r["n"])
    old = []
    if os.path.exists("academics.json"):
        old = json.load(open("academics.json"))
    if len(rows) < len(old):
        sys.exit(f"Only {len(rows)} schools built (was {len(old)}). Not publishing.")
    json.dump(rows, open("academics.json", "w"), indent=1)
    json.dump(ids, open("academics_ids.json", "w"), indent=1, sort_keys=True)
    if review:
        with open("academics_review.txt", "a") as fh:
            fh.write("\n".join(review) + "\n")
    print(f"{len(rows)} schools written; {len(review)} new ID lookups")


if __name__ == "__main__":
    main()
