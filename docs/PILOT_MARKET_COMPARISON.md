# Pilot market comparison (Ghatkesar origin, tomato, 2026-12-19)

Prices as recorded from data.gov.in; unit not supplied (Rs/Quintal assumed). Net proceeds are **not** computed because no row has a verified yard and no road distance exists; computing it would require inventing coordinates.

| Market | Type (inferred) | Variety / Grade | Min–Max / Modal | Comparison group | Road km | Eligible for live recommendation? | Reason |
|---|---|---|---|---|---|---|---|
| Shankarapally APMC | Wholesale APMC | Local / Local | 1100–1500 / 1250 | G1 (alone) | n/a | No | Yard unverified; no peer in group |
| Vanasthalipuram RBZ | Rythu Bazar | Other / Grade A | 1300 / 1300 | G2 (alone) | n/a | No | Retail-style administered price; yard unverified; no peer |
| Pavilion Ground, Khammam RBZ | Rythu Bazar | Deshi / FAQ | 2600 / 2600 | G3 (alone) | n/a | No | Same, plus ~156 km straight-line (far) |
| Sattupalli (Ramalayam) RBZ | Rythu Bazar | Tomato / FAQ | 2600 / 2600 | G4 (alone) | n/a | No | Same, plus ~233 km straight-line (far) |

Observations (not recommendations):
- The 2600 vs 1250–1300 gap is not a like-for-like difference. Different variety/grade labels, different market types and a flat committee-set price on both 2600 rows. It must not be read as "Khammam pays double".
- To make a valid comparison you need at least two wholesale yards, verified, with the same commodity/variety/grade/unit and prices within 2 days.

## What would unlock a real comparison
1. Verify each yard's physical location from an authoritative source (APMC/Marketing Department listing, official map or on-site) and record evidence, verifier and date in `markets.json`.
2. Confirm AGMARKNET name/code link (the feed gives no code; check the AGMARKNET market list).
3. Collect several days of feed data and find ≥2 wholesale yards in range with matching variety/grade.
4. Confirm the price unit with data.gov.in/AGMARKNET documentation.
