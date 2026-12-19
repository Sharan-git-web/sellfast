"""Live smoke test for the data.gov.in adapter. Needs DATA_GOV_IN_API_KEY. Makes ONE real request.
Usage: DATA_GOV_IN_API_KEY=... python -m app.tools.live_smoke
Prints the outcome and validation diagnostics; never prints the key. Exit 0 only if official records were fetched."""
import json
import sys
from .. import config


def main() -> int:
    if not config.DATA_GOV_IN_API_KEY:
        print("DATA_GOV_IN_API_KEY is not set - nothing was called. See docs/DATA_SOURCES.md.")
        return 2
    from ..db import init_db
    from ..services.market_data import adapter
    init_db()
    config.ALLOW_SIMULATED_FALLBACK = False  # a smoke test must never be satisfied by fixtures
    out = adapter.get_prices()
    print("mode:", out["mode"], "| notice:", out["notice"])
    print("diagnostics:", json.dumps(out["diagnostics"], default=list, indent=2))
    for r in out["records"]:
        print(f"  {r['market_name']:<16} {r['commodity']} {r['variety']}/{r['grade']} modal={r['modal_price']} {r['price_unit']} reported={r['reported_date']}")
    if out["mode"] != "official":
        print("FAILED: no official records.")
        return 1
    print(f"OK: {len(out['records'])} official record(s) for our markets.")
    print("Next: compare the printed market names with docs/MARKET_VERIFICATION.md before marking any market verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
