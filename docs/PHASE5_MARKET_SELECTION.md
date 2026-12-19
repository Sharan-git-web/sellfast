# Phase 5 — Telangana pilot market selection

Evidence date: 2026-12-19 (one-day data.gov.in snapshot; recorded in `backend/tests/fixtures/real_agmarknet_2026-12-19.json`).
Nothing here is invented. Anything not supplied by the feed is marked **not supplied**.

## 1. The four real Telangana tomato records

| # | Market (exact feed string) | District | AGMARKNET code | Commodity | Variety | Grade | Min | Max | Modal | Unit | Date | Type |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `Vanasthalipuram,RBZ` | Ranga Reddy | not supplied | Tomato | Other | Grade A | 1300 | 1300 | 1300 | not supplied (assumed Rs/Quintal) | 19/12/2026 | Rythu Bazar (inferred from "RBZ") |
| 2 | `Pavilion Ground,Khammam,RBZ` | Khammam | not supplied | Tomato | Deshi | FAQ | 2600 | 2600 | 2600 | not supplied (assumed Rs/Quintal) | 19/12/2026 | Rythu Bazar (inferred) |
| 3 | `Shankarapally APMC` | Ranga Reddy | not supplied | Tomato | Local | Local | 1100 | 1500 | 1250 | not supplied (assumed Rs/Quintal) | 19/12/2026 | APMC wholesale (inferred from "APMC") |
| 4 | `Sattupalli (Ramalayam),RBZ` | Khammam | not supplied | Tomato | Tomato | FAQ | 2600 | 2600 | 2600 | not supplied (assumed Rs/Quintal) | 19/12/2026 | Rythu Bazar (inferred) |

Notes: the feed has no unit, no arrivals and no market code field. "RBZ"/"APMC" are name suffixes; the feed does not state the market type, so that is an inference (flagged as such everywhere).

## 2. Pilot suitability for a Ghatkesar-area farmer

Origin is always the farmer's confirmed location; Ghatkesar (17.4510837, 78.6843022, a Nominatim mandal centroid) is only the pilot test origin.

| # | Physical yard identified? | Yard coordinates | Road distance (OSRM) | Wholesale or Rythu Bazar | Suitable for pilot? |
|---|---|---|---|---|---|
| 1 Vanasthalipuram RBZ | **No.** Only lead: a gym node whose address text says "near Rythu Bazaar" (OSM node 10902985403). That is a business, not the market. | none | **not computed** (no yard) | Rythu Bazar | **No** — retail-style, and yard unverified |
| 2 Pavilion Ground, Khammam RBZ | **No.** Nominatim finds nothing for "Pavilion Ground Khammam". A different Khammam "Rythu Bazaar" greengrocer node (way 61056752) exists but is not shown to be the Pavilion Ground one. | none | **not computed** | Rythu Bazar | **No** — unverified and far |
| 3 Shankarapally APMC | **No.** No OSM/Nominatim result for the APMC yard. | none | **not computed** | APMC wholesale | **Best candidate, but blocked** until yard is verified |
| 4 Sattupalli (Ramalayam) RBZ | **No.** No result. | none | **not computed** | Rythu Bazar | **No** — unverified and far |

For orientation only (straight line from Ghatkesar to the *town*, NOT a yard, NOT a road distance, never used by the app): Shankarpalli ≈ 58 km, Vanasthalipuram ≈ 18 km, Khammam ≈ 156 km, Sattupalli ≈ 233 km. Khammam and Sattupalli are beyond the 100 km default limit even before road winding.

Overpass (the OSM feature query) returned errors from all four public mirrors during this phase, so a feature-level search could not be completed. Treat "no yard found" as "not found with the tools available", not "does not exist". Human field/web verification is needed.

## 3. Grade comparability

Strict matching is kept: commodity + variety + grade + unit must all match.

- Searched for official AGMARKNET / data.gov.in documentation defining "FAQ", "Local" and "Grade A" as equivalent: **none found**. FAO describes FAQ ("fair average quality") as loosely and subjectively defined; AGMARK standards define 2–3 grades per commodity, but nothing maps the feed's labels to each other.
- Therefore **FAQ, Local and Grade A are NOT combined.** Rows 2 and 4 share grade FAQ but differ in variety (Deshi vs Tomato), so they are also separate groups.
- Result: four rows → four singleton comparison groups. No group has two or more markets. (Locked by test `test_recorded_telangana_tomato_rows_are_not_mutually_comparable`.)

## 4. Pilot shortlist

**Candidates, in order, with what is missing**
1. **Shankarapally APMC** (Ranga Reddy, wholesale) — only wholesale yard with a tomato price near Hyderabad. Missing: yard identity/coordinates with evidence, AGMARKNET code/name link confirmation, a second market with the same variety/grade.
2. **Vantamamidi APMC** (Siddipet; existing candidate OSM way 539777686) — wholesale and already linked by feed name, but **no tomato row** on 19/12/2026. Missing: tomato record.
3. **Gudimalkapur** (candidate OSM way 357756368) — **not in the feed at all** that day. Missing: feed presence, name link.

**Exclude**
- Vanasthalipuram RBZ, Pavilion Ground RBZ, Sattupalli RBZ: Rythu Bazar prices are set administratively by market committees for direct farmer-to-consumer sale (sources are descriptive, e.g. [Wikipedia](https://en.wikipedia.org/wiki/Rythu_bazaar), [The News Minute](https://www.thenewsminute.com/telangana/rythu-bazaar-20-telangana-govt-attempting-revamp-farm-fresh-veggies-retail-50898)); they are not wholesale market-clearing prices and are the wrong comparison for a farmer selling a wholesale lot. Also yards unverified; Khammam/Sattupalli are too far.
- Bowenpally: no coordinates (locality point deliberately removed), not found in feed.

## 5. Verdict: is a valid live recommendation possible?

**No.** Today there is one comparable wholesale tomato record near Hyderabad (Shankarapally, Local/Local) and no second record with the same variety and grade; every market is also unverified. The app correctly returns `no_price_record` / `unverified_market` / `no_suitable_market` and shows no demo prices as live. No recommendation was manufactured.

Single-day snapshot caveat: the feed is dated 19/12/2026 only; other days may give different coverage. Re-run `python -m app.tools.live_smoke` on several days before deciding.

## 6. Security verification (no key printed)

| Check | Result |
|---|---|
| Exposed key in Git history | 0 occurrences of its prefix across all commits (single commit `3797fef`) |
| `backend/.env` ignored | Yes (`.gitignore:7 *.env`) |
| Key in `frontend/dist` | 0 files |
| Logs | httpx/httpcore at WARNING + redaction filter for `api-key`/`subscription-key` (tests exist) |
| History cleanup needed? | **No** |
| Key rotated? | **No — `backend/.env` still holds the exposed key.** It also sits in the Claude chat transcript. **Rotate it on data.gov.in and replace it locally yourself.** I did not print or request a new key. |

## 7. Demo deployment

See `docs/DEMO_DEPLOYMENT_CHECKLIST.md`. Nothing was deployed and no services were created.
