"""Print market verification status and the open checklist. Read-only; never marks anything verified.
Usage: python -m app.tools.market_status"""
import json
from ..db import init_db, all_markets


def main():
    init_db()
    for m in all_markets():
        print(f"\n== {m['market_id']}  [{m['verification_status'].upper()}]  {m['market_name']}")
        print(f"   coordinates : {m['latitude']}, {m['longitude']}  (candidate: {m['location_candidate_url'] or 'none'})")
        todo = []
        if not m["has_coordinates"]: todo.append("locate the exact yard and record coordinates")
        if not m["location_verified"]: todo.append("verify yard location with evidence + verifier + date")
        if m["agmarknet_market_code"] is None: todo.append("record the AGMARKNET market code")
        if not m["link_verified"]: todo.append("match AGMARKNET market name to this yard with evidence + verifier + date")
        for t in todo: print("   [ ]", t)
        if not todo: print("   all checks recorded")
    print("\nSee docs/MARKET_VERIFICATION.md for how to record evidence in app/data/markets.json.")


if __name__ == "__main__":
    main()
