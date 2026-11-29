#!/usr/bin/env python3
"""
verify.py — the gate that decides whether a freshly built dataset is publishable.

Guards against the failure mode the old workflow could not see: a crawl that
"completes" with a handful of records (truncated response, WAF page parsed as
JSON, empty master list) and then quietly replaces a good dashboard with an
empty one.

Exit 0 = publish, exit 1 = refuse and keep the last good build.
"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "data")

MIN_PROJECTS = 2000      # Jaipur district holds ~2,419 registered projects
MIN_PROMOTERS = 500
MIN_FIELDS = ("projects", "promoters", "units", "plots", "area", "saleable", "builtUp",
              "sold", "unsold", "cases")


def die(msg):
    print(f"REFUSING TO PUBLISH: {msg}")
    sys.exit(1)


def main():
    for f in ("meta.json", "projects.json"):
        p = os.path.join(DATA, f)
        if not os.path.exists(p):
            die(f"{f} missing — did pipeline/build.py run?")
        if os.path.getsize(p) < 64:
            die(f"{f} is {os.path.getsize(p)} bytes")

    with open(os.path.join(DATA, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    with open(os.path.join(DATA, "projects.json"), encoding="utf-8") as fh:
        proj = json.load(fh)
    t = meta.get("totals") or {}

    for k in MIN_FIELDS:
        if k not in t:
            die(f"meta.totals.{k} missing")

    print(f"asOf={meta.get('asOf')}  projects={t['projects']}  promoters={t['promoters']}  "
          f"units={t['units']}  plots={t['plots']}  area={t['area']}  "
          f"(built-up {t['builtUp']} + saleable {t['saleable']})  sold={t['sold']}  "
          f"unsold={t['unsold']}  cases={t['cases']}")

    if len(proj) != t["projects"]:
        die(f"projects.json has {len(proj)} rows but meta says {t['projects']}")
    if t["projects"] < MIN_PROJECTS:
        die(f"only {t['projects']} projects (expected >={MIN_PROJECTS})")
    if t["promoters"] < MIN_PROMOTERS:
        die(f"only {t['promoters']} promoters (expected >={MIN_PROMOTERS})")
    # guard the QPR cache: a half-filled raw_qpr/ silently drops every Sold/Unsold figure
    # and the whole QPR tab, so refuse to publish a dataset that lost it
    if t.get("sold", 0) < 10000:
        die(f"only {t.get('sold')} booked units in the payload — the QPR cache is incomplete")
    qcov = (meta.get("coverage") or {}).get("qprQ") or {}
    if qcov.get("n", 0) < 1500:
        die(f"only {qcov.get('n')} projects carry a QPR — the QPR cache is incomplete")

    if not any(p.get("regDate") for p in proj):
        die("no registration dates parsed")

    # every project must carry the identity the UI keys on
    missing = [p for p in proj if not p.get("id") or not p.get("name")]
    if missing:
        die(f"{len(missing)} project rows without id/name")

    detail = os.path.join(DATA, "detail")
    n_detail = len([f for f in os.listdir(detail) if f.endswith(".json")]) if os.path.isdir(detail) else 0
    if n_detail and n_detail < len(proj) * 0.9:
        die(f"only {n_detail} detail files for {len(proj)} projects")

    # The SQLite mirror is a published artefact too: catch a truncated or
    # unindexed file here rather than in someone's first query.
    check_database(os.path.join(DATA, "jaipur_rera.db"), len(proj))

    size = sum(os.path.getsize(os.path.join(dp, f))
               for dp, _, fns in os.walk(DATA) for f in fns)
    print(f"detail_files={n_detail}  db_rows={len(proj)}  payload={size/1048576:.1f} MB")
    print("dataset checks passed")


def check_database(db, n_projects):
    if not os.path.exists(db):
        die("jaipur_rera.db missing")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        try:
            check = con.execute("PRAGMA quick_check").fetchone()[0]
            n_db = con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            n_idx = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' "
                                "AND name LIKE 'ix_%'").fetchone()[0]
        except sqlite3.DatabaseError as e:
            die(f"jaipur_rera.db is not a readable SQLite file: {e}")
        if check != "ok":
            die(f"jaipur_rera.db failed its integrity check: {check}")
        if n_db != n_projects:
            die(f"jaipur_rera.db has {n_db} projects but projects.json has {n_projects}")
        if n_idx < 5:
            die(f"jaipur_rera.db has only {n_idx} indexes — the schema is not the one build.py writes")
    finally:
        con.close()


if __name__ == "__main__":
    main()
