#!/usr/bin/env python3
"""
Auxiliary Jaipur datasets that are not per-project:
  - registered agents (real-estate agents) in Jaipur district
  - the full statewide complaint register (filtered to Jaipur builders/projects)
  - the violation-of-act register
These are small, single-call endpoints.
"""
import json
import os

from crawl import _request, API, DISTRICT_JAIPUR, ROOT

AUX = os.path.join(ROOT, "raw", "aux")


def dump(path, obj):
    """Write atomically: a killed run must not leave a truncated register that
    build.py would then read as empty (or fail to parse)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(tmp, path)


def main():
    os.makedirs(AUX, exist_ok=True)

    agents = _request(f"{API}/GetAgents", {"districtId": DISTRICT_JAIPUR, "tehsilId": 0,
                                           "agentName": "", "registrationNo": ""})
    dump(os.path.join(AUX, "agents.json"), agents)
    print("agents:", len(agents.get("Data") or []))

    complaints = _request(f"{API}/GetComplaintDetailsWebsite", {
        "compalaint_no": "", "complainant": "", "complaint_status": "",
        "respondent_name": "", "ComplaintTypeId": 0, "actionType": "Complaint"})
    dump(os.path.join(AUX, "complaints.json"), complaints)
    print("complaints:", len(complaints.get("Data") or []))

    for action in ("Appeal", "Order"):
        try:
            d = _request(f"{API}/GetComplaintDetailsWebsite", {
                "compalaint_no": "", "complainant": "", "complaint_status": "",
                "respondent_name": "", "ComplaintTypeId": 0, "actionType": action})
            dump(os.path.join(AUX, f"complaints_{action.lower()}.json"), d)
            print(f"{action}:", len(d.get("Data") or []))
        except Exception as e:  # noqa: BLE001 - optional register
            print(f"{action}: unavailable ({e})")

    # Status lookups for the complaint register; the portal 404s this endpoint
    # today, and build.py does not need it, so a failure is reported and ignored.
    try:
        d = _request(f"{API}/GetDDl_StatusForGrievance")
        dump(os.path.join(AUX, "complaint_status_master.json"), d)
        print("status master:", str(d)[:200])
    except Exception as e:  # noqa: BLE001
        print("status master unavailable:", e)


if __name__ == "__main__":
    main()
