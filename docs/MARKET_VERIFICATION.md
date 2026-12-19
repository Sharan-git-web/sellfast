# Market verification (HUMAN REQUIRED)

**Status 2026-12-19: no market is verified.** Nothing here was checked on the ground, and no AGMARKNET record could be
matched (no data.gov.in key). The app therefore (a) never recommends an unverified market from live data, and
(b) shows unverified markets only for clearly-labelled DEMO data when `DEMO_ALLOW_UNVERIFIED=true`.

Run `cd backend && .venv/bin/python -m app.tools.market_status` for the live checklist.

## Verification report (2026-12-19, after the first real data.gov.in call)

**Nothing is verified.** No market has verified yard coordinates, an AGMARKNET code, evidence, a verifier or a verification date.
Real-feed observation: the Telangana feed that day had 68 rows from 19 markets; **none in Hyderabad district**.

### Gudimalkapur Vegetable Market
| Field | Status |
|---|---|
| Physical yard | NOT confirmed. OSM has a *building* named "Gudimalkapur Vegetable Market" ([way/357756368](https://www.openstreetmap.org/way/357756368)). A second OSM hit (node/8315262230) is a supermarket and was rejected. |
| Yard gate coordinates | **None verified.** Candidate polygon centre 17.38335, 78.43615 (NOT a gate). Used only for demo routing. |
| AGMARKNET market name | Assumed "Gudimalkapur". **Not present in the live feed** on 2026-12-19 under any commodity. |
| AGMARKNET market code | Unknown (not guessed) |
| Evidence / verified by / date | none / none / none |
| Missing | gate coordinates + evidence; the feed's real name (or proof it does not report); code |

### Vantimamidi Vegetable Market
| Field | Status |
|---|---|
| Physical yard | NOT confirmed. OSM `amenity=marketplace` polygon ([way/539777686](https://www.openstreetmap.org/way/539777686)), Siddipet district. |
| Yard gate coordinates | **None verified.** Candidate polygon centre 17.70999, 78.61328 (NOT a gate). |
| AGMARKNET market name | **Feed spelling observed: "Vantamamidi APMC"** (district Siddipet; 13 rows for other commodities on 2026-12-19, **no tomato row**). The earlier assumed spelling "Vantimamidi" does not exist in the feed. Recorded in `markets.json`; identity with the OSM yard is still unverified. |
| AGMARKNET market code | Unknown (the feed does not return codes) |
| Evidence / verified by / date | none / none / none |
| Missing | proof that "Vantamamidi APMC" = the OSM yard; gate coordinates; code; a day on which it reports tomato |

### Bowenpally Market
| Field | Status |
|---|---|
| Physical yard | NOT located. OpenStreetMap has no market feature for it. |
| Yard gate coordinates | **None.** The earlier locality point (Bowenpally Post Office) was **removed**: a locality is not a yard. The market is excluded from every recommendation (`missing_location`). |
| AGMARKNET market name | Assumed "Bowenpally". **Not present in the live feed** on 2026-12-19 under any commodity. |
| AGMARKNET market code | Unknown |
| Evidence / verified by / date | none / none / none |
| Missing | the yard itself, its coordinates, its feed name/ID, evidence |

### Leads (not in `markets.json`; not verified; for the next verification pass)
The only Telangana markets that reported **tomato** on 2026-12-19 were: *Pavilion Ground, Khammam, RBZ*; *Sattupalli (Ramalayam), RBZ*; *Shankarapally APMC* (Ranga Reddy); *Vanasthalipuram, RBZ* (Ranga Reddy). "RBZ" appears to denote a Rythu Bazar (a farmer-to-consumer market - a different kind of market from a wholesale APMC yard; confirm before comparing them). OSM searches found no yard for Shankarapally and only an unrelated shop near the Vanasthalipuram Rythu Bazar, so no coordinates are proposed. Whether the pilot should track these markets instead is a **product decision for you**.

## Checklist per market (all must be done by a person)
1. **Locate the yard.** Visit or use a trusted source (state marketing board / APMC page, or a dated satellite image) to find the yard's main gate. Record address and gate coordinates. Do not use a locality, village or district centre.
2. **Evidence for the location.** URL or note (e.g. APMC notice, photo reference), your name, today's date.
3. **Match the AGMARKNET record.** With a data.gov.in key run `python -m app.tools.live_smoke` and look at the exact `market` strings/districts the feed uses for tomatoes; also check the AGMARKNET portal's market list for the code. Confirm that the name refers to this yard (not a similarly-named market in another district).
4. **Evidence for the link.** URL/note showing the feed/portal entry, your name, date. Record `market_code` if one exists.
5. Edit `backend/app/data/markets.json` (example below), restart the API, re-run `market_status`.

```json
"location": {"latitude": 0.0, "longitude": 0.0, "verified": true,
  "evidence_url": "https://…", "evidence_note": "gate coordinates read from …",
  "verified_by": "Your Name", "verified_at": "YYYY-MM-DD", "source": "…", "note": "…"},
"agmarknet_link": {"market_name": "exact feed string", "market_code": "…", "verified": true,
  "evidence_url": "https://…", "evidence_note": "…", "verified_by": "Your Name", "verified_at": "YYYY-MM-DD"}
```
The loader **ignores `verified: true` unless evidence (URL or note), verifier and date are all present**, and a market is verified only when both location and link are. Never copy values you have not checked.
