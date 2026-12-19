from collections import Counter
from datetime import date
from urllib.parse import quote
from ..market_data.adapter import get_prices, notice_text
from ..market_data.freshness import freshness
from ..routing.osrm import route
from ..profit.engine import Costs, net_for_market, rank
from ...db import all_markets
from ... import config

MAX_DATE_GAP_DAYS = 2


def directions_url(o_lat, o_lng, d_lat, d_lng):
    return (f"https://www.google.com/maps/dir/?api=1&origin={o_lat},{o_lng}"
            f"&destination={d_lat},{d_lng}&travelmode=driving")


def _inr(x):
    return f"₹{x:,.0f}"


def explain_te(best, runner, rk, mode_simulated) -> str:
    """Template-based Telugu explanation. Numbers come straight from the engine; nothing is invented."""
    parts = []
    if mode_simulated:
        parts.append("ఇది డెమో (నమూనా) ధరలతో చేసిన ఉదాహరణ మాత్రమే, నిజమైన ధరలు కావు.")
    nm = best["market_name"]
    parts.append(f"మీరు ఇచ్చిన వివరాల ప్రకారం, {nm}లో అమ్మితే ఖర్చులు తీసివేసిన తర్వాత సుమారు {_inr(best['net']['net_proceeds'])} మిగిలే అవకాశం ఉంది.")
    if best["route"]["distance_km"] is not None:
        parts.append(f"ఈ మార్కెట్ సుమారు {best['route']['distance_km']} కిలోమీటర్ల దూరంలో ఉంది, ప్రయాణానికి సుమారు {round(best['route']['duration_minutes'])} నిమిషాలు పడుతుంది.")
    parts.append(f"ధర {best['price']['reported_date']} నాటి సమాచారం.")
    if runner:
        if rk["is_close"]:
            parts.append(f"రెండవ ఎంపిక {runner['market_name']} (సుమారు {_inr(runner['net']['net_proceeds'])}). రెండింటి మధ్య తేడా తక్కువ ({_inr(rk['difference'])}), కాబట్టి ఫలితం దాదాపు సమానం. ధరను నిర్ధారించుకుని నిర్ణయించండి.")
        else:
            parts.append(f"రెండవ ఎంపిక {runner['market_name']} (సుమారు {_inr(runner['net']['net_proceeds'])}). తేడా సుమారు {_inr(rk['difference'])}.")
    parts.append("మార్కెట్ ధరలు సూచనా ధరలు మాత్రమే, హామీ కాదు. వెళ్లే ముందు మార్కెట్‌లో ధరను నిర్ధారించుకోండి.")
    return " ".join(parts)


def explain_hi(best, runner, rk, mode_simulated) -> str:
    """Template-based Hindi explanation. Numbers come straight from the engine; nothing is invented."""
    parts = []
    if mode_simulated:
        parts.append("यह केवल डेमो (नकली) कीमतों पर आधारित उदाहरण है, वास्तविक कीमतें नहीं।")
    nm = best["market_name"]
    parts.append(f"आपके विवरण के अनुसार, {nm} में बेचने पर खर्च घटाने के बाद लगभग {_inr(best['net']['net_proceeds'])} बचने की संभावना है।")
    if best["route"]["distance_km"] is not None:
        parts.append(f"यह मंडी लगभग {best['route']['distance_km']} किलोमीटर दूर है, यात्रा में लगभग {round(best['route']['duration_minutes'])} मिनट लगेंगे।")
    parts.append(f"कीमत {best['price']['reported_date']} की जानकारी पर आधारित है।")
    if runner:
        if rk["is_close"]:
            parts.append(f"दूसरा विकल्प {runner['market_name']} (लगभग {_inr(runner['net']['net_proceeds'])}) है। दोनों के बीच अंतर बहुत कम ({_inr(rk['difference'])}) है, इसलिए कीमत की पुष्टि कर निर्णय लें।")
        else:
            parts.append(f"दूसरा विकल्प {runner['market_name']} (लगभग {_inr(runner['net']['net_proceeds'])}) है। अंतर लगभग {_inr(rk['difference'])} है।")
    parts.append("मंडी की कीमतें केवल सांकेतिक हैं, गारंटी नहीं। जाने से पहले मंडी में कीमत की पुष्टि करें।")
    return " ".join(parts)


def explain_en(best, runner, rk, mode_simulated) -> str:
    """Template-based English explanation. Numbers come straight from the engine; nothing is invented."""
    parts = []
    if mode_simulated:
        parts.append("This is an example using DEMO (simulated) prices, not real prices.")
    nm = best["market_name"]
    parts.append(f"Based on your details, selling at {nm} is estimated to leave about {_inr(best['net']['net_proceeds'])} after costs.")
    if best["route"]["distance_km"] is not None:
        parts.append(f"This market is about {best['route']['distance_km']} km away, around {round(best['route']['duration_minutes'])} minutes by road.")
    parts.append(f"Price reported on {best['price']['reported_date']}.")
    if runner:
        if rk["is_close"]:
            parts.append(f"Runner-up is {runner['market_name']} (about {_inr(runner['net']['net_proceeds'])}). The gap is small ({_inr(rk['difference'])}), so treat as close and confirm prices.")
        else:
            parts.append(f"Runner-up is {runner['market_name']} (about {_inr(runner['net']['net_proceeds'])}). Difference is about {_inr(rk['difference'])}.")
    parts.append("Market prices are indicative, not guaranteed. Confirm prices at the market before travelling.")
    return " ".join(parts)


NO_MARKET_TE = "సమీపంలో తగిన మార్కెట్ దొరకలేదు."
NO_MARKET_HI = "पास में कोई उपयुक्त मंडी नहीं मिली।"
NO_MARKET_EN = "No suitable nearby market found."
DATA_DOWN_TE = "మేము పరిశీలించే మార్కెట్లకు అధికారిక ధరలు ఇప్పుడు అందుబాటులో లేవు. డెమో ధరలు చూపించడం లేదు."
DATA_DOWN_HI = "हमारी ट्रैक की गई मंडियों की आधिकारिक कीमतें अभी उपलब्ध नहीं हैं। डेमो कीमतें नहीं दिखाई जा रही हैं।"
DATA_DOWN_EN = "Official prices for the markets we track are not available right now. Demo prices are NOT being shown instead."
ARRIVALS_NOTE = ("Arrival quantity is only what was reported arriving at the market. It is NOT buying capacity or "
                 "demand and is never used in ranking.")

# reason code -> (Telugu, English). Every exclusion shown to the user comes from this table.
REASONS = {
    "no_price_record": ("ఈ మార్కెట్‌కు ఈ పంట ధర రికార్డ్ లేదు", "No price record for this crop at this market"),
    "missing_essential_data": ("అవసరమైన సమాచారం లేదు", "Essential price data is missing"),
    "not_equivalent": ("ఇతర మార్కెట్లతో పోల్చలేము (రకం/గ్రేడ్/యూనిట్/పంట వేరు)", "Not comparable (different commodity, variety, grade or unit)"),
    "date_mismatch": ("ధర తేదీ ఇతర మార్కెట్లతో సరిపోలదు", "Price report date too far from the other markets"),
    "stale_price": ("ధర చాలా పాతది (48 గంటల కంటే ఎక్కువ)", "Price is stale (older than the allowed age)"),
    "mixed_sources": ("డెమో మరియు అధికారిక డేటా కలపలేము", "Simulated and official data are never mixed"),
    "missing_location": ("మార్కెట్ యార్డ్ స్థానం తెలియదు", "Exact market-yard location is not known"),
    "unverified_market": ("మార్కెట్ ఇంకా ధృవీకరించలేదు", "Market is not verified"),
    "too_far": ("చాలా దూరం — సిఫార్సు చేయము", "Too far — not recommended"),
    "route_unavailable": ("రూట్ లేదు — ర్యాంక్ చేయలేము", "Route unavailable — not ranked"),
    "no_positive_proceeds": ("ఖర్చులు ఆదాయం కంటే ఎక్కువ — సిఫార్సు చేయము", "Costs exceed revenue — not recommended"),
}


REASONS_HI = {
    "no_price_record": "इस मंडी में इस फसल की कीमत का रिकॉर्ड नहीं है",
    "missing_essential_data": "आवश्यक कीमत जानकारी उपलब्ध नहीं है",
    "not_equivalent": "अन्य मंडियों से तुलना योग्य नहीं (किस्म/ग्रेड/इकाई/फसल अलग)",
    "date_mismatch": "कीमत की तारीख अन्य मंडियों से बहुत अलग है",
    "stale_price": "कीमत पुरानी है (अनुमत समय से अधिक)",
    "mixed_sources": "डेमो और आधिकारिक डेटा को मिलाया नहीं जाता",
    "missing_location": "मंडी यार्ड का सटीक स्थान ज्ञात नहीं है",
    "unverified_market": "मंडी अभी सत्यापित नहीं है",
    "too_far": "बहुत दूर — अनुशंसा नहीं की जाती",
    "route_unavailable": "रूट उपलब्ध नहीं — रैंक नहीं किया जा सकता",
    "no_positive_proceeds": "खर्च आय से अधिक है — अनुशंसा नहीं की जाती",
}


def _excl(m, code):
    te, en = REASONS[code]
    return {"market_id": m["market_id"], "market_name": m["market_name"], "reason_code": code,
            "reason_te": te, "reason_hi": REASONS_HI.get(code, en), "reason_en": en}


def effective_limit(req_limit):
    lim = req_limit if req_limit else config.MAX_TRAVEL_KM
    return max(1.0, min(float(lim), config.MAX_TRAVEL_KM_CEILING))


def ineligible_reason(route_row, net, limit_km):
    """Why a routed market must never be recommended (None = eligible). Price alone never makes a market eligible."""
    km = route_row["distance_km"]
    if km is None:
        return "route_unavailable"
    if km > limit_km:
        return "too_far"
    if net["net_proceeds"] is not None and net["net_proceeds"] <= 0:
        return "no_positive_proceeds"
    return None


def enforce_verified(mode: str) -> bool:
    """Live data always needs verified markets. Simulated demo data may show unverified ones only if configured."""
    return not (mode == "simulated" and config.DEMO_ALLOW_UNVERIFIED)


def _essential_ok(r) -> bool:
    return bool(r.get("modal_price") and r["modal_price"] > 0 and r.get("reported_date") and r.get("price_unit")
                and r.get("commodity"))


def compute(req: dict) -> dict:
    prices = get_prices("Tomato", "Telangana")
    mode = prices["mode"]
    directory = {r["market_id"]: r for r in all_markets()}
    recs = list(prices["records"])
    limit_km = effective_limit(req.get("max_distance_km"))
    need_verified = enforce_verified(mode)
    excluded: list[dict] = []

    # 0. never compare across data sources
    if recs and len({bool(r["is_simulated"]) for r in recs}) > 1:
        keep_sim = False  # mixed input is a bug upstream: keep neither side silently, drop simulated
        for r in [x for x in recs if x["is_simulated"] != keep_sim]:
            excluded.append(_excl(directory[r["market_id"]], "mixed_sources"))
        recs = [x for x in recs if x["is_simulated"] == keep_sim]

    # 1. every directory market must have a record
    by_market = {r["market_id"]: r for r in recs}
    for mid, m in directory.items():
        if mid not in by_market and not any(e["market_id"] == mid for e in excluded):
            excluded.append(_excl(m, "no_price_record"))

    # 2. essential data + staleness
    ok = []
    for r in recs:
        m = directory[r["market_id"]]
        if not _essential_ok(r):
            excluded.append(_excl(m, "missing_essential_data")); continue
        fr = freshness(r["reported_date"])
        if fr["age_hours"] > config.PRICE_MAX_AGE_HOURS:
            excluded.append(_excl(m, "stale_price")); continue
        ok.append(r)

    # 3. equivalence: same commodity, variety, grade, unit (majority group), report dates within MAX_DATE_GAP_DAYS
    combo = Counter((r["commodity"].lower(), r["variety"], r["grade"], r["price_unit"]) for r in ok)
    ref = combo.most_common(1)[0][0] if combo else None
    comparable = []
    for r in ok:
        if (r["commodity"].lower(), r["variety"], r["grade"], r["price_unit"]) != ref:
            excluded.append(_excl(directory[r["market_id"]], "not_equivalent")); continue
        comparable.append(r)
    newest = max((date.fromisoformat(r["reported_date"]) for r in comparable), default=None)
    final = []
    for r in comparable:
        if (newest - date.fromisoformat(r["reported_date"])).days > MAX_DATE_GAP_DAYS:
            excluded.append(_excl(directory[r["market_id"]], "date_mismatch")); continue
        final.append(r)

    # 4. physical-market gates (location known, verified when required)
    routable = []
    for r in final:
        m = directory[r["market_id"]]
        if not m["has_coordinates"]:
            excluded.append(_excl(m, "missing_location")); continue
        if need_verified and not m["verified"]:
            excluded.append(_excl(m, "unverified_market")); continue
        routable.append(r)

    # 5. routing, costs, distance/profit eligibility
    c = Costs(req.get("transport_rate_per_km"), req.get("round_trip", True),
              req.get("handling_cost_per_quintal", 0), req.get("storage_cost_per_quintal_day", 0),
              req.get("waiting_days", 0), req.get("spoilage_rate_percent", 0) / 100, req.get("other_known_costs", 0))
    o_lat, o_lng = req["origin_lat"], req["origin_lng"]
    rows = []
    for r in routable:
        m = directory[r["market_id"]]
        rt = route(o_lat, o_lng, m["market_id"], m["latitude"], m["longitude"])
        net = net_for_market(req["quantity"], req["unit"], r["modal_price"], r["price_unit"], rt["distance_km"], c)
        reason = ineligible_reason(rt, net, limit_km)
        price = {k: r[k] for k in ("variety", "grade", "min_price", "max_price", "modal_price", "price_unit",
                                   "reported_date", "retrieved_at", "source", "is_simulated", "arrival_quantity")}
        if r.get("arrival_quantity") is not None:
            price["arrival_note"] = ARRIVALS_NOTE
        rows.append({
            "market_id": m["market_id"], "market_name": m["market_name"], "district": m["district"], "address": m["address"],
            "verified": m["verified"],
            "verification": {"status": m["verification_status"], "location_verified": bool(m["location_verified"]),
                             "price_link_verified": bool(m["link_verified"]), "note": m["verification_note"],
                             "location_source": m["location_source"], "agmarknet_market_code": m["agmarknet_market_code"]},
            "price": price, "freshness": freshness(r["reported_date"]),
            "route": rt, "net": net, "eligible": reason is None, "ineligible_reason": reason,
            "ineligible_te": REASONS[reason][0] if reason else None,
            "ineligible_hi": REASONS_HI.get(reason, REASONS[reason][1]) if reason else None,
            "ineligible_en": REASONS[reason][1] if reason else None,
            "directions_url": directions_url(o_lat, o_lng, m["latitude"], m["longitude"]),
        })
    rk = rank([{"market_id": x["market_id"], "net_proceeds": x["net"]["net_proceeds"] if x["eligible"] else None} for x in rows])
    pos = {mid: i for i, mid in enumerate(rk["ranked_ids"])}
    rows.sort(key=lambda x: (0, pos[x["market_id"]]) if x["market_id"] in pos else (1 if x["eligible"] else 2, x["route"]["distance_km"] or 1e9))
    rows = rows[:3]
    byid = {x["market_id"]: x for x in rows}
    best = byid.get(rk["ranked_ids"][0]) if rk["ranked_ids"] else None
    runner = byid.get(rk["ranked_ids"][1]) if len(rk["ranked_ids"]) > 1 else None
    any_eligible = any(x["eligible"] for x in rows)
    data_down = mode == "unavailable"
    return {
        "data_mode": mode, "data_notice": prices["notice"], "data_notice_text": prices.get("notice_text"),
        "data_unavailable": data_down,
        "data_unavailable_te": DATA_DOWN_TE if data_down else None,
        "data_unavailable_hi": DATA_DOWN_HI if data_down else None,
        "data_unavailable_en": DATA_DOWN_EN if data_down else None,
        "markets": rows, "excluded": excluded, "max_distance_km": limit_km,
        "policy": {"verified_markets_required": need_verified, "max_distance_km": limit_km,
                   "max_price_age_hours": config.PRICE_MAX_AGE_HOURS, "max_report_date_gap_days": MAX_DATE_GAP_DAYS},
        "best_market_id": best["market_id"] if best else None,
        "runner_up_market_id": runner["market_id"] if runner else None,
        "difference": rk["difference"], "is_close": rk["is_close"],
        "needs_transport_rate": c.transport_rate_per_km is None and any_eligible,
        "no_suitable_market": (not any_eligible) and not data_down,
        "no_suitable_market_te": NO_MARKET_TE if (not any_eligible and not data_down) else None,
        "no_suitable_market_hi": NO_MARKET_HI if (not any_eligible and not data_down) else None,
        "no_suitable_market_en": NO_MARKET_EN if (not any_eligible and not data_down) else None,
        "quality_note": f"Price is for variety '{ref[1]}', grade '{ref[2]}'; your stated quality is not priced separately." if ref else None,
        "verification_warning": bool(best and not best["verified"]),
        "explanation_te": explain_te(best, runner, rk, mode == "simulated") if best else None,
        "explanation_hi": explain_hi(best, runner, rk, mode == "simulated") if best else None,
        "explanation_en": explain_en(best, runner, rk, mode == "simulated") if best else None,
        "disclaimer_te": "మార్కెట్ ధరలు సూచనా ధరలు మాత్రమే, హామీ కాదు. వెళ్లే ముందు ధరను నిర్ధారించుకోండి.",
        "disclaimer_hi": "मंडी की कीमतें केवल सांकेतिक हैं, गारंटी नहीं। जाने से पहले कीमत की पुष्टि करें।",
        "disclaimer_en": "Market prices are indicative, not guaranteed. Confirm prices at the market before travelling.",
        "assumptions": {"transport_rate_per_km": c.transport_rate_per_km, "round_trip": c.round_trip,
                        "handling_cost_per_quintal": c.handling_cost_per_quintal,
                        "storage_cost_per_quintal_day": c.storage_cost_per_quintal_day,
                        "spoilage_rate_percent": req.get("spoilage_rate_percent", 0),
                        "other_known_costs": c.other_known_costs, "waiting_days": c.waiting_days,
                        "max_distance_km": limit_km},
    }
