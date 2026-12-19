"""Repeatable, idempotent seeder for the 60-crop Sell Smart AI simulation engine.

Run standalone:
  cd backend && .venv/Scripts/python.exe -m app.tools.seed_multicrop

Provenance guarantees:
- All generated prices, arrivals, demand figures, and simulated transport assumptions live in
  dedicated `sim_*` tables with `source = 'SELLSMART_SIMULATION_V1'` and `is_simulated = 1`.
- Never overwrites or modifies live AGMARKNET rows in `market_prices`, `live_markets`, or `official_markets`.
- Running repeatedly produces ZERO duplicates (PRIMARY KEY + INSERT OR REPLACE / deterministic IDs).
"""
from __future__ import annotations
import json
import random
from datetime import date, datetime, timedelta, timezone
from ..db import db
from .crops_catalog import build_crops_master

SIM_SOURCE = "SELLSMART_SIMULATION_V1"
SIM_STATUS = "SYNTHETIC_SIMULATION"
SEED_DATE = date(2026, 12, 19)

MULTICROP_SCHEMA = """
CREATE TABLE IF NOT EXISTS crops_master(
  crop_id TEXT PRIMARY KEY, english_name TEXT NOT NULL, telugu_name TEXT NOT NULL,
  category TEXT NOT NULL, standard_unit TEXT NOT NULL, kg_per_unit REAL NOT NULL,
  shelf_life_days INTEGER NOT NULL, shelf_life_category TEXT NOT NULL,
  perishability TEXT NOT NULL, default_spoilage_rate REAL NOT NULL,
  storage_cost_per_quintal_day REAL NOT NULL, packaging_cost_per_quintal REAL NOT NULL,
  handling_cost_per_quintal REAL NOT NULL, temperature_sensitivity TEXT NOT NULL,
  storage_requirements TEXT, suitable_vehicles_json TEXT NOT NULL,
  quality_grades_json TEXT NOT NULL, price_band_min REAL NOT NULL,
  price_band_max REAL NOT NULL, aliases_json TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS crop_varieties(
  variety_id TEXT PRIMARY KEY, crop_id TEXT NOT NULL REFERENCES crops_master(crop_id),
  variety_name TEXT NOT NULL, is_default INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS sim_markets(
  market_id TEXT PRIMARY KEY, market_name TEXT NOT NULL, market_type TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'Telangana', district_name TEXT NOT NULL,
  mandal_name TEXT, latitude REAL NOT NULL, longitude REAL NOT NULL,
  is_rythu_bazar INTEGER NOT NULL DEFAULT 0, is_real_reference INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL, record_status TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sim_transport_vehicles(
  vehicle_id TEXT PRIMARY KEY, vehicle_category TEXT NOT NULL,
  capacity_kg REAL NOT NULL, rate_per_km REAL NOT NULL,
  min_trip_charge REAL NOT NULL, fixed_trip_charge REAL NOT NULL,
  loading_cost_per_quintal REAL NOT NULL, unloading_cost_per_quintal REAL NOT NULL,
  return_trip_factor REAL NOT NULL DEFAULT 2.0,
  source TEXT NOT NULL, record_status TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sim_storage_spoilage(
  crop_id TEXT PRIMARY KEY REFERENCES crops_master(crop_id),
  shelf_life_days INTEGER NOT NULL, shelf_life_category TEXT NOT NULL,
  perishability TEXT NOT NULL, expected_spoilage_rate REAL NOT NULL,
  storage_cost_per_quintal_day REAL NOT NULL, temperature_sensitivity TEXT NOT NULL,
  suitable_storage_conditions TEXT, source TEXT NOT NULL, record_status TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS market_crop_availability(
  id TEXT PRIMARY KEY,
  market_id TEXT NOT NULL REFERENCES sim_markets(market_id),
  crop_id TEXT NOT NULL REFERENCES crops_master(crop_id),
  variety_id TEXT REFERENCES crop_varieties(variety_id),
  availability_status TEXT NOT NULL DEFAULT 'available',
  source TEXT NOT NULL,
  last_updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mca_market ON market_crop_availability(market_id);
CREATE INDEX IF NOT EXISTS idx_mca_crop ON market_crop_availability(crop_id);
CREATE INDEX IF NOT EXISTS idx_mca_market_crop ON market_crop_availability(market_id, crop_id);

CREATE TABLE IF NOT EXISTS sim_crop_prices(
  price_id TEXT PRIMARY KEY, crop_id TEXT NOT NULL REFERENCES crops_master(crop_id),
  variety TEXT NOT NULL, grade TEXT NOT NULL,
  market_id TEXT NOT NULL REFERENCES sim_markets(market_id),
  min_price REAL NOT NULL, max_price REAL NOT NULL, modal_price REAL NOT NULL,
  price_unit TEXT NOT NULL DEFAULT 'Rs/Quintal', reported_date TEXT NOT NULL,
  created_at TEXT NOT NULL, source_type TEXT NOT NULL,
  source TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 1, record_status TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sim_market_arrivals(
  arrival_id TEXT PRIMARY KEY, crop_id TEXT NOT NULL REFERENCES crops_master(crop_id),
  market_id TEXT NOT NULL REFERENCES sim_markets(market_id),
  arrival_quantity REAL NOT NULL, arrival_unit TEXT NOT NULL DEFAULT 'Quintals',
  seasonal_factor REAL NOT NULL, reported_date TEXT NOT NULL,
  source TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 1, record_status TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sim_market_demand(
  demand_id TEXT PRIMARY KEY, crop_id TEXT NOT NULL REFERENCES crops_master(crop_id),
  market_id TEXT NOT NULL REFERENCES sim_markets(market_id),
  demand_level TEXT NOT NULL, estimated_demand_qty REAL NOT NULL,
  supply_availability TEXT NOT NULL, demand_trend TEXT NOT NULL,
  reported_date TEXT NOT NULL, source TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 1,
  record_status TEXT NOT NULL);
"""

# 5 standardized transport vehicle classes
VEHICLES = [
    ("VC01", "Three-wheeler cargo", 500.0, 14.0, 300.0, 0.0, 4.0, 4.0, 2.0),
    ("VC02", "Mini truck", 1000.0, 18.0, 450.0, 100.0, 4.0, 4.0, 2.0),
    ("VC03", "Pickup truck", 1800.0, 24.0, 650.0, 150.0, 3.5, 3.5, 2.0),
    ("VC04", "Small commercial vehicle", 3500.0, 32.0, 950.0, 250.0, 3.0, 3.0, 2.0),
    ("VC05", "Larger commercial vehicle", 8000.0, 46.0, 1600.0, 400.0, 2.5, 2.5, 2.0),
]

# Real reference markets (Rythu Bazars & major APMCs around Hyderabad/Ghatkesar/Telangana)
# Additional simulation markets are strictly tagged with SIM-MKT-* IDs and is_real_reference=0
SIM_MARKETS_SEED = [
    # Real reference Rythu Bazars & APMCs (exact coordinates verified from OSM earlier where available)
    ("vanasthalipuram_rbz", "Vanasthalipuram Rythu Bazar", "Rythu Bazar", "Ranga Reddy", "Hayathnagar", 17.3303, 78.5683, 1, 1),
    ("kukatpally_rbz", "Kukatpally Rythu Bazar", "Rythu Bazar", "Medchal Malkajgiri", "Kukatpally", 17.4931, 78.4054, 1, 1),
    ("uppal_rbz_sim", "Uppal Rythu Bazar (Sim)", "Rythu Bazar", "Medchal Malkajgiri", "Uppal", 17.4058, 78.5591, 1, 0),
    ("ghatkesar_rbz_sim", "Ghatkesar Local Market (Sim)", "Local Market", "Medchal Malkajgiri", "Ghatkesar", 17.4494, 78.6853, 0, 0),
    ("lb_nagar_rbz_sim", "Saroornagar Rythu Bazar (Sim)", "Rythu Bazar", "Ranga Reddy", "Saroornagar", 17.3569, 78.5321, 1, 0),
    ("mehdipatnam_rbz_sim", "Mehdipatnam Rythu Bazar (Ref)", "Rythu Bazar", "Hyderabad", "Asifnagar", 17.3951, 78.4357, 1, 1),
    ("bowenpally_amc_sim", "Bowenpally Market Yard (Sim)", "APMC", "Medchal Malkajgiri", "Balanagar", 17.4661, 78.4727, 0, 0),
    ("gudimalkapur_amc_sim", "Gudimalkapur Vegetable Market (Sim)", "APMC", "Hyderabad", "Asifnagar", 17.3834, 78.4361, 0, 1),
    ("shankarapally_apmc", "Shankarapally APMC", "APMC", "Ranga Reddy", "Shankarpally", 17.4567, 78.1310, 0, 1),
    ("chevella_apmc", "Chevella APMC", "APMC", "Ranga Reddy", "Chevella", 17.3062, 78.1370, 0, 1),
    ("bibinagar_amc_sim", "Bibinagar Market Yard (Sim)", "APMC", "Yadadri Bhuvanagiri", "Bibinagar", 17.4754, 78.7985, 0, 0),
    ("bhongir_rbz_sim", "Bhongir Rythu Bazar (Sim)", "Rythu Bazar", "Yadadri Bhuvanagiri", "Bhongir", 17.5105, 78.8942, 1, 0),
    ("vantimamidi_amc_sim", "Vantimamidi Vegetable Market (Sim)", "APMC", "Siddipet", "Mulug", 17.7100, 78.6133, 0, 1),
    ("siddipet_rbz", "Siddipet Rythu Bazar", "Rythu Bazar", "Siddipet", "Siddipet Urban", 18.0056, 78.8961, 1, 1),
    ("kalwakurthy_apmc", "Kalwakurthy APMC", "APMC", "Nagarkurnool", "Kalwakurthy", 16.6721, 78.4881, 0, 1),
    ("khammam_pavilion_rbz", "Pavilion Ground Rythu Bazar, Khammam", "Rythu Bazar", "Khammam", "Khammam Urban", 17.2465, 80.1500, 1, 1),
    ("sattupalli_rbz", "Sattupalli (Ramalayam) Rythu Bazar", "Rythu Bazar", "Khammam", "Sattupally", 17.2114, 80.8345, 1, 1),
    ("adilabad_rbz", "Adilabad Rythu Bazar", "Rythu Bazar", "Adilabad", "Adilabad Urban", 19.6759, 78.5340, 1, 1),
    ("choutuppal_amc_sim", "Choutuppal AMC (Sim)", "APMC", "Yadadri Bhuvanagiri", "Choutuppal", 17.2533, 78.8981, 0, 0),
    ("ibrahimpatnam_amc_sim", "Ibrahimpatnam AMC (Sim)", "APMC", "Ranga Reddy", "Ibrahimpatnam", 17.1873, 78.6476, 0, 0),
    ("medchal_amc_sim", "Medchal Market Yard (Sim)", "APMC", "Medchal Malkajgiri", "Medchal", 17.6297, 78.4814, 0, 0),
    ("sangareddy_rbz_sim", "Sangareddy Rythu Bazar (Sim)", "Rythu Bazar", "Sangareddy", "Sangareddy", 17.6140, 78.0818, 1, 0),
    ("warangal_amc_sim", "Enumamula Market Yard, Warangal (Sim)", "APMC", "Warangal", "Warangal", 17.9890, 79.6050, 0, 0),
    ("hanumakonda_rbz_sim", "Hanumakonda Rythu Bazar (Sim)", "Rythu Bazar", "Hanumakonda", "Hanumakonda", 18.0072, 79.5584, 1, 0),
    ("nalgonda_amc_sim", "Nalgonda AMC (Sim)", "APMC", "Nalgonda", "Nalgonda", 17.0541, 79.2671, 0, 0),
    ("suryapet_amc_sim", "Suryapet AMC (Sim)", "APMC", "Suryapet", "Suryapet", 17.1415, 79.6236, 0, 0),
    ("karimnagar_rbz_sim", "Karimnagar Rythu Bazar (Sim)", "Rythu Bazar", "Karimnagar", "Karimnagar", 18.4386, 79.1288, 1, 0),
    ("nizamabad_amc_sim", "Nizamabad AMC (Sim)", "APMC", "Nizamabad", "Nizamabad North", 18.6725, 78.0941, 0, 0),
    ("mahabubnagar_rbz_sim", "Mahabubnagar Rythu Bazar (Sim)", "Rythu Bazar", "Mahabubnagar", "Mahabubnagar", 16.7488, 78.0035, 1, 0),
    ("vikarabad_amc_sim", "Vikarabad AMC (Sim)", "APMC", "Vikarabad", "Vikarabad", 17.3381, 77.9045, 0, 0),
    ("jagtial_amc_sim", "Jagtial AMC (Sim)", "APMC", "Jagtial", "Jagtial", 18.7895, 78.9120, 0, 0),
    ("mancherial_amc_sim", "Mancherial AMC (Sim)", "APMC", "Mancherial", "Mancherial", 18.8714, 79.4443, 0, 0),
    ("kothagudem_amc_sim", "Kothagudem AMC (Sim)", "APMC", "Bhadradri Kothagudem", "Kothagudem", 17.5500, 80.6197, 0, 0),
    ("gadwal_amc_sim", "Gadwal AMC (Sim)", "APMC", "Jogulamba Gadwal", "Gadwal", 16.2335, 77.8049, 0, 0),
    ("jangaon_amc_sim", "Jangaon AMC (Sim)", "APMC", "Jangaon", "Jangaon", 17.7219, 79.1604, 0, 0),
    ("kamareddy_amc_sim", "Kamareddy AMC (Sim)", "APMC", "Kamareddy", "Kamareddy", 18.3204, 78.3422, 0, 0),
    ("medak_amc_sim", "Medak AMC (Sim)", "APMC", "Medak", "Medak", 18.0462, 78.2608, 0, 0),
    ("wanaparthy_amc_sim", "Wanaparthy AMC (Sim)", "APMC", "Wanaparthy", "Wanaparthy", 16.3623, 78.0628, 0, 0),
    ("narayanpet_amc_sim", "Narayanpet AMC (Sim)", "APMC", "Narayanpet", "Narayanpet", 16.7458, 77.4981, 0, 0),
    ("asifabad_amc_sim", "Asifabad AMC (Sim)", "APMC", "Kumaram Bheem Asifabad", "Asifabad", 19.3575, 79.2869, 0, 0),
    ("mulugu_amc_sim", "Mulugu AMC (Sim)", "APMC", "Mulugu", "Mulugu", 18.1920, 79.9420, 0, 0),
    ("bhupalpally_amc_sim", "Bhupalpally AMC (Sim)", "APMC", "Jayashankar Bhupalpally", "Bhupalpally", 18.4368, 79.8650, 0, 0),
]


def seed_multicrop(quiet: bool = False) -> dict:
    crops = build_crops_master()
    assert len(crops) == 60, f"Expected 60 crops, got {len(crops)}"
    rng = random.Random(20261219)  # deterministic seed for repeatable simulations
    ts = datetime.now(timezone.utc).isoformat()
    dates = [(SEED_DATE - timedelta(days=d)).isoformat() for d in (0, 1, 2)]

    with db() as c:
        c.executescript(MULTICROP_SCHEMA)
        c.execute("CREATE INDEX IF NOT EXISTS ix_sim_price_cm ON sim_crop_prices(crop_id, market_id, reported_date)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_sim_price_crop ON sim_crop_prices(crop_id, reported_date)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_sim_arr_cm ON sim_market_arrivals(crop_id, market_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_sim_dem_cm ON sim_market_demand(crop_id, market_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_sim_mkts_rbz ON sim_markets(is_rythu_bazar, district_name)")

        # 1. Seed 60 crops + varieties + storage/spoilage assumptions
        n_vars = 0
        for cp in crops:
            c.execute(
                """INSERT OR REPLACE INTO crops_master VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    cp["crop_id"], cp["english_name"], cp["telugu_name"], cp["category"],
                    cp["standard_unit"], cp["kg_per_unit"], cp["shelf_life_days"],
                    cp["shelf_life_category"], cp["perishability"], cp["default_spoilage_rate"],
                    cp["storage_cost_per_quintal_day"], cp["packaging_cost_per_quintal"],
                    cp["handling_cost_per_quintal"], cp["temperature_sensitivity"],
                    cp["storage_requirements"], json.dumps(cp["suitable_vehicles"]),
                    json.dumps(cp["quality_grades"]), cp["price_band_min"], cp["price_band_max"],
                    json.dumps(cp["aliases"], ensure_ascii=False), 1,
                ),
            )
            for idx, vname in enumerate(cp["common_varieties"]):
                vid = f"{cp['crop_id']}_v{idx + 1}"
                c.execute(
                    "INSERT OR REPLACE INTO crop_varieties(variety_id, crop_id, variety_name, is_default) VALUES (?,?,?,?)",
                    (vid, cp["crop_id"], vname, 1 if idx == 0 else 0),
                )
                n_vars += 1
            c.execute(
                "INSERT OR REPLACE INTO sim_storage_spoilage VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    cp["crop_id"], cp["shelf_life_days"], cp["shelf_life_category"],
                    cp["perishability"], cp["default_spoilage_rate"],
                    cp["storage_cost_per_quintal_day"], cp["temperature_sensitivity"],
                    cp["storage_requirements"], SIM_SOURCE, SIM_STATUS,
                ),
            )

        # 2. Seed 5 vehicle categories
        for v in VEHICLES:
            c.execute(
                "INSERT OR REPLACE INTO sim_transport_vehicles VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (*v, SIM_SOURCE, SIM_STATUS),
            )

        # 3. Seed 42 markets
        for m in SIM_MARKETS_SEED:
            c.execute(
                "INSERT OR REPLACE INTO sim_markets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (m[0], m[1], m[2], "Telangana", m[3], m[4], m[5], m[6], m[7], m[8], SIM_SOURCE, SIM_STATUS),
            )

        # 4. Seed internally consistent prices, availability, arrivals, and demand across ALL 60 crops
        # Core Hyderabad/pilot corridor markets carry all 60 crops; outer markets carry broad multi-crop sets
        core_ids = {m[0] for m in SIM_MARKETS_SEED[:15]}
        price_rows = []
        avail_rows = []
        arr_rows = []
        dem_rows = []

        for cp in crops:
            pmin_band, pmax_band = cp["price_band_min"], cp["price_band_max"]
            variety = cp["common_varieties"][0]
            grade = cp["quality_grades"][0]
            is_grain = cp["category"] in ("Grains and Cereals", "Pulses and Oilseeds")

            for m in SIM_MARKETS_SEED:
                mid = m[0]
                is_rbz = bool(m[7])
                # Rythu Bazars focus on Vegetables & Fruits (still carry select grains), APMCs carry everything
                if mid not in core_ids:
                    if is_rbz and is_grain and rng.random() > 0.25:
                        continue
                    if not is_rbz and rng.random() > 0.65:
                        continue

                # Slight realistic market premium/discount (bigger wholesale APMCs vs local Rythu Bazars)
                market_factor = rng.uniform(0.86, 1.14)
                base_modal = pmin_band + (pmax_band - pmin_band) * rng.uniform(0.25, 0.85)
                base_modal *= market_factor

                for d_idx, dt in enumerate(dates):
                    if d_idx > 0 and mid not in core_ids:
                        continue  # multi-day trend series for core 15 markets
                    day_jitter = rng.uniform(0.95, 1.05) if d_idx > 0 else 1.0
                    modal = round(max(200.0, base_modal * day_jitter), 0)
                    spread = round(modal * rng.uniform(0.06, 0.16), 0)
                    mn = round(max(100.0, modal - spread), 0)
                    mx = round(modal + spread, 0)
                    pid = f"{mid}__{cp['crop_id']}__{dt}"
                    price_rows.append((
                        pid, cp["crop_id"], variety, grade, mid, mn, mx, modal,
                        "Rs/Quintal", dt, ts, "simulation", SIM_SOURCE, 1, SIM_STATUS,
                    ))

                # Explicit flexible M:N market-crop availability relationship
                avail_rows.append((
                    f"mca__{mid}__{cp['crop_id']}", mid, cp["crop_id"],
                    f"{cp['crop_id']}_v1", "available", SIM_SOURCE, ts,
                ))

                # Arrivals (only latest day for speed & cleanliness)
                base_arr = rng.uniform(40, 420) if is_grain else rng.uniform(12, 160)
                if cp["perishability"] == "very_high":
                    base_arr *= 0.65
                seas = round(rng.uniform(0.82, 1.24), 2)
                arr_rows.append((
                    f"arr__{mid}__{cp['crop_id']}__{dates[0]}", cp["crop_id"], mid,
                    round(base_arr * seas, 1), "Quintals", seas, dates[0], SIM_SOURCE, 1, SIM_STATUS,
                ))

                # Demand
                demand_qty = round(base_arr * rng.uniform(0.75, 1.45), 1)
                ratio = demand_qty / max(1.0, base_arr)
                d_level = "high" if ratio >= 1.15 else ("medium" if ratio >= 0.9 else "low")
                supply = "tight" if ratio >= 1.2 else ("balanced" if ratio >= 0.9 else "surplus")
                trend = rng.choice(["rising", "stable", "softening"])
                dem_rows.append((
                    f"dem__{mid}__{cp['crop_id']}__{dates[0]}", cp["crop_id"], mid,
                    d_level, demand_qty, supply, trend, dates[0], SIM_SOURCE, 1, SIM_STATUS,
                ))

        c.executemany(
            "INSERT OR REPLACE INTO market_crop_availability VALUES (?,?,?,?,?,?,?)",
            avail_rows,
        )
        c.executemany(
            "INSERT OR REPLACE INTO sim_crop_prices VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            price_rows,
        )
        c.executemany(
            "INSERT OR REPLACE INTO sim_market_arrivals VALUES (?,?,?,?,?,?,?,?,?,?)",
            arr_rows,
        )
        c.executemany(
            "INSERT OR REPLACE INTO sim_market_demand VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            dem_rows,
        )

        summary = {
            "crops_master": c.execute("SELECT COUNT(*) FROM crops_master").fetchone()[0],
            "crop_varieties": c.execute("SELECT COUNT(*) FROM crop_varieties").fetchone()[0],
            "sim_markets": c.execute("SELECT COUNT(*) FROM sim_markets").fetchone()[0],
            "market_crop_availability": c.execute("SELECT COUNT(*) FROM market_crop_availability").fetchone()[0],
            "sim_transport_vehicles": c.execute("SELECT COUNT(*) FROM sim_transport_vehicles").fetchone()[0],
            "sim_storage_spoilage": c.execute("SELECT COUNT(*) FROM sim_storage_spoilage").fetchone()[0],
            "sim_crop_prices": c.execute("SELECT COUNT(*) FROM sim_crop_prices").fetchone()[0],
            "sim_market_arrivals": c.execute("SELECT COUNT(*) FROM sim_market_arrivals").fetchone()[0],
            "sim_market_demand": c.execute("SELECT COUNT(*) FROM sim_market_demand").fetchone()[0],
            "source": SIM_SOURCE,
            "record_status": SIM_STATUS,
        }

    if not quiet:
        print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    seed_multicrop(quiet=False)
