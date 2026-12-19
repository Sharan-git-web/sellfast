# Sell Smart AI Telangana Demo Dataset

## Purpose
This package is a broad, UI-ready **demonstration dataset** for showcasing the Sell Smart AI location selector, agricultural context, market pages, price comparison, transport calculator and map components.

## Contents and record counts
- District name reference list: 33 rows.
- Demo mandals: 198 rows.
- Demo villages: 990 rows.
- Demo settlements: 990 rows.
- Synthetic farm-field observations: 150 rows.
- Synthetic agricultural statistics: 264 rows.
- Synthetic markets: 33 rows.
- Synthetic market price observations: 132 rows.
- Synthetic route estimates: 33 rows.
- Synthetic vehicle assumptions: 5 rows.

## Critical labeling
This is NOT an official or production-ready Telangana GIS/market dataset.
- The 33 district names are included as administrative name references.
- The government planning department page reports Telangana's administrative totals as 33 districts, 589 mandals and 10,891 villages; those statewide totals are not a claim that this package contains the complete official list.
- Mandal names outside a small set of pilot-area name references are synthetic demo names.
- Village and settlement names other than the Ghatkesar pilot place-name reference are synthetic.
- All generated coordinates are approximate demo points, not official centroids or survey coordinates.
- All farm records, agricultural statistics, mandi names, prices, arrivals, routes and transport rates are synthetic.
- No polygon boundaries or actual road network are included.
- Never use this package to advise real farmers or make actual financial decisions.

## Recommended application behavior
Use the `name_status`, `coordinate_status`, `record_status`, `verification_status` and route status fields to show visible DEMO labels in the UI.
For a hackathon demonstration, the app may display the generated values only when clearly marked "Demo data".
Keep real verified records in separate production tables and never mix them silently with demo rows.

## Sources
- Telangana Planning Department download page: https://www.planning.telangana.gov.in/download/download
- TGRAC BaseLayers MapServer: https://tgrac.telangana.gov.in/arcgis/rest/services/TGIIC_Folder/BaseLayers/MapServer
- TGRAC Master Administrative Boundary MapServer: https://tgrac.telangana.gov.in/arcgis/rest/services/Master_Administrative_Folder/Master_Administrative_Boundary/MapServer
- Telangana Statistical Abstract 2022: https://telangana.gov.in/wp-content/uploads/2023/05/Telangana-State-Statistical-Abstract-2022-1.pdf
- Community GeoJSON boundary reference: https://github.com/gggodhwani/telangana_boundaries (not used as authoritative production geometry in this package).

## Import
Use the CSVs as demo seed data. Do not import these rows into production tables without retaining their demo status.
