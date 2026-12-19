# DATA STATUS - Sell Smart AI hackathon demo (generated 2026-12-19T06:09:56Z)

**Bottom line:** NO real data could be retrieved in this build (no network egress, no data.gov.in key). Every real-data table is empty or UNAVAILABLE. Nothing was invented. Re-run `python scripts/run_all.py` with a key on a networked machine to fill the package.

| Item | Status | Count / detail |
|---|---|---|
| Mandi price records (Telangana tomato, latest per market+variety) | UNAVAILABLE | 0 records; dates: n/a; fresh (<=48h): 0; STALE: 0 |
| Markets in feed / located / selected | none | 0 rows, 0 selected |
| Origin (Ghatkesar) | UNVERIFIED | 17.4494, 78.6853 |
| Road routes (OSRM) | none | 0 rows |
| Vehicle capacities | ESTIMATED | 5 nominal classes, not quotations |
| Transport rates, loading, unloading, market fee, storage, spoilage | UNAVAILABLE | no real quote/tariff obtained; engine marks markets INCOMPLETE (upper bound only) |
| Ranked markets, real/estimated assumptions | CALCULATED | 0 ranked rows (INCOMPLETE rows listed separately) |
| Ranked markets, SAMPLE assumptions | SAMPLE - NOT REAL DATA | 0 rows; only for UI demo |

## What is real / estimated / sample / missing
- **Real:** only rows with status VERIFIED or CALCULATED that carry a source URL and timestamp. Count of real price rows: 0.
- **Estimated:** vehicle capacities (nominal class payload).
- **Sample:** everything in `DEMO_ASSUMPTIONS_SAMPLE.csv` and `sample_scenarios` in `demo_rankings.json`. The UI must show "SAMPLE - NOT REAL DATA".
- **Missing:** see `run_log.json` for the reason each stage failed.

## Stage log
- **prices**: UNAVAILABLE - DATA_GOV_API_KEY not set
- **origin_osm**: UNAVAILABLE - ConnectionError
- **origin**: UNVERIFIED - 0 source point(s) found; default kept
- **markets**: UNAVAILABLE - 0 markets in feed, 0 located, 0 selected (no price feed)
- **routes**: UNAVAILABLE - 0/0 routed

## Validation
33/33 checks passed. Details: `validation_output.txt`.
NOTE: the data-content checks pass vacuously because the tables are empty; they become meaningful once real data is loaded.
