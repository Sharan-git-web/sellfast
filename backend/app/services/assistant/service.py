"""Natural-language bilingual (Telugu + English) assistant orchestrator.

Extracts farmer intent & entities from free-form text and delegates ALL numerical
calculations strictly to the deterministic profit/recommendation engine.
Never fabricates prices, distances, or profit figures.
"""
from __future__ import annotations
import re
from ..geocoding.nominatim import resolve as geocode_resolve
from ..platform_data import compare_markets_detailed, pick_best_vehicle_for_quantity, save_recommendation_record

# Known pilot reference settlements (UNVERIFIED until 2nd source confirmed)
KNOWN_PLACES = {
    "ghatkesar": {"name": "Ghatkesar", "lat": 17.4494, "lng": 78.6853, "status": "UNVERIFIED"},
    "ఘట్కేసర్": {"name": "Ghatkesar", "lat": 17.4494, "lng": 78.6853, "status": "UNVERIFIED"},
    "ఘట్‌కేసర్": {"name": "Ghatkesar", "lat": 17.4494, "lng": 78.6853, "status": "UNVERIFIED"},
    "pocharam": {"name": "Pocharam", "lat": 17.4418, "lng": 78.6650, "status": "UNVERIFIED"},
    "పోచారం": {"name": "Pocharam", "lat": 17.4418, "lng": 78.6650, "status": "UNVERIFIED"},
    "uppal": {"name": "Uppal", "lat": 17.4058, "lng": 78.5591, "status": "UNVERIFIED"},
    "ఉప్పల్": {"name": "Uppal", "lat": 17.4058, "lng": 78.5591, "status": "UNVERIFIED"},
    "bibinagar": {"name": "Bibinagar", "lat": 17.4754, "lng": 78.7985, "status": "UNVERIFIED"},
    "బీబీనగర్": {"name": "Bibinagar", "lat": 17.4754, "lng": 78.7985, "status": "UNVERIFIED"},
}

CROP_PATTERNS = [
    ("tomato", re.compile(r"tomato(es)?|టమాట|టొమాట|tamatar", re.I)),
]

UNSUPPORTED_CROPS = re.compile(
    r"\b(onion|potato|chilli|chillies|rice|paddy|cotton|maize|corn|wheat|brinjal|okra|mango|banana)\b|"
    r"(ఉల్లి|బంగాళాదుంప|మిర్చి|వరి|పత్తి|మొక్కజొన్న|గోధుమ|వంకాయ|బెండ|మామిడి|అరటి)",
    re.I,
)

VARIETY_PATTERNS = [
    ("Deshi", re.compile(r"\b(deshi|desi|country)\b|దేశీ|నాటు", re.I)),
    ("Local", re.compile(r"\blocal\b|లోకల్", re.I)),
    ("Hybrid", re.compile(r"\bhybrid\b|హైబ్రిడ్", re.I)),
]

QUALITY_PATTERNS = [
    ("good", re.compile(r"\b(good|best|fresh|grade\s*a|first|top)\b|మంచి|ఉత్తమ|గ్రేడ్\s*ఎ", re.I)),
    ("poor", re.compile(r"\b(poor|low|damaged|soft|bad)\b|తక్కువ|పాడైన", re.I)),
    ("average", re.compile(r"\b(average|medium|normal|faq|ok)\b|సాధారణ|మధ్యస్త", re.I)),
]

QTY_UNIT_PAT = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(kg|kgs|kilograms?|quintals?|qtl|q|కిలోలు|కిలోల|కిలో|కేజీలు|కేజీల|కేజీ|క్వింటాళ్లు|క్వింటాళ్ల|క్వింటాల్|క్వింటా)",
    re.I,
)

LOCATION_PATTERNS = [
    re.compile(r"(?:from|at|in|near)\s+([A-Za-z][A-Za-z\s-]{2,35}?)(?:[.,?!]|\s+(?:which|where|should|to|market|mandi|selling|sell|i\s+have)|$)", re.I),
    re.compile(r"([ఀ-౿A-Za-z]+)\s*(?:నుండి|నుంచి|గ్రామం|మండలం|లో)", re.I),
]

WAIT_PAT = re.compile(
    r"(?:wait|hold|store)\s*(?:for)?\s*(\d{1,2})\s*day|(\d{1,2})\s*(?:రోజులు|రోజు|day)",
    re.I,
)

VEHICLE_PAT = [
    ("VC01", re.compile(r"\b(auto|3[- ]?wheeler|three[- ]?wheeler)\b|ఆటో", re.I)),
    ("VC02", re.compile(r"\b(mini\s*truck|small\s*pickup|tata\s*ace|chota\s*hathi)\b|మినీ\s*ట్రక్", re.I)),
    ("VC03", re.compile(r"\b(pickup|bolero)\b|పికప్", re.I)),
    ("VC04", re.compile(r"\b(lcv|light\s*(?:commercial\s*)?truck|dcm)\b", re.I)),
    ("VC05", re.compile(r"\b(medium\s*truck|lorry)\b|లారీ", re.I)),
]


def _normalize_unit(raw: str) -> str:
    r = raw.lower()
    if any(k in r for k in ("q", "క్వింటా")):
        return "quintal"
    return "kg"


def _detect_language(text: str) -> str:
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    return "en"


def extract_entities(text: str, context: dict | None = None) -> dict:
    ctx = dict(context or {})
    t = (text or "").strip()

    crop = ctx.get("crop")
    unsupported_crop = None
    for name, pat in CROP_PATTERNS:
        if pat.search(t):
            crop = name
            break
    if not crop:
        um = UNSUPPORTED_CROPS.search(t)
        if um:
            unsupported_crop = um.group(0)

    variety = ctx.get("variety")
    for name, pat in VARIETY_PATTERNS:
        if pat.search(t):
            variety = name
            break

    quality = ctx.get("quality") or "average"
    for name, pat in QUALITY_PATTERNS:
        if pat.search(t):
            quality = name
            break

    quantity = ctx.get("quantity")
    unit = ctx.get("unit")
    qm = QTY_UNIT_PAT.search(t)
    if qm:
        quantity = float(qm.group(1).replace(",", ""))
        unit = _normalize_unit(qm.group(2))

    waiting_days = ctx.get("waiting_days", 0)
    if re.search(r"\btoday\b|ఈరోజే|ఈరోజు", t, re.I):
        waiting_days = 0
    else:
        wm = WAIT_PAT.search(t)
        if wm:
            waiting_days = int(wm.group(1) or wm.group(2))

    vehicle_id = ctx.get("vehicle_id")
    for vid, pat in VEHICLE_PAT:
        if pat.search(t):
            vehicle_id = vid
            break

    location_name = ctx.get("village")
    lat = ctx.get("lat")
    lng = ctx.get("lng")
    location_status = ctx.get("location_status")

    tl = t.lower()
    for key, info in KNOWN_PLACES.items():
        if key in tl:
            location_name = info["name"]
            lat, lng = info["lat"], info["lng"]
            location_status = info["status"]
            break

    if not lat:
        for pat in LOCATION_PATTERNS:
            lm = pat.search(t)
            if lm:
                cand = lm.group(1).strip()
                if cand.lower() in ("tomato", "tomatoes", "kg", "quintal", "which", "sell"):
                    continue
                location_name = cand
                break

    return {
        "language": _detect_language(t),
        "crop": crop,
        "unsupported_crop": unsupported_crop,
        "variety": variety,
        "quantity": quantity,
        "unit": unit,
        "quality": quality,
        "village": location_name,
        "lat": lat,
        "lng": lng,
        "location_status": location_status,
        "waiting_days": waiting_days,
        "vehicle_id": vehicle_id,
    }


def _inr(v: float | None) -> str:
    if v is None:
        return "N/A"
    return f"₹{v:,.0f}"


def handle_chat(
    message: str,
    context: dict | None = None,
    use_sample_assumptions: bool = True,
    session_id: str | None = None,
    language_override: str | None = None,
) -> dict:
    ext = extract_entities(message, context)
    lang = language_override or ext["language"]

    # Check unsupported crop explicitly
    if ext.get("unsupported_crop") and not ext.get("crop"):
        return {
            "status": "unsupported_crop",
            "language": lang,
            "extracted": ext,
            "missing_fields": ["crop"],
            "reply_en": f"Right now Sell Smart AI pilot supports Tomato only (you mentioned '{ext['unsupported_crop']}'). Tell me your tomato quantity and village to get a market recommendation.",
            "reply_te": f"ప్రస్తుతం Sell Smart AI పైలట్ టమాటాకు మాత్రమే అందుబాటులో ఉంది (మీరు '{ext['unsupported_crop']}' చెప్పారు). టమాటా పరిమాణం మరియు మీ గ్రామం పేరు చెప్పండి.",
            "suggestions": ["500 kg tomatoes from Ghatkesar", "నా దగ్గర 500 కిలోల టమాటాలు ఉన్నాయి, ఘట్కేసర్ నుండి ఏ మార్కెట్‌లో అమ్మాలి?"],
            "recommendation": None,
        }

    # Resolve village via Nominatim only if village text extracted without coordinates
    if ext.get("village") and (ext.get("lat") is None or ext.get("lng") is None):
        geo = geocode_resolve(f"{ext['village']}, Telangana", limit=1)
        if geo["status"] == "ok" and geo["candidates"]:
            c0 = geo["candidates"][0]
            ext["lat"] = c0["latitude"]
            ext["lng"] = c0["longitude"]
            ext["village"] = c0["display_name"].split(",")[0].strip()
            ext["location_status"] = "GEOCODED_UNVERIFIED"

    missing = []
    if not ext.get("crop"):
        missing.append("crop")
    if not ext.get("quantity") or not ext.get("unit"):
        missing.append("quantity")
    if ext.get("lat") is None or ext.get("lng") is None:
        missing.append("location")

    if missing:
        asks_en, asks_te = [], []
        if "crop" in missing:
            asks_en.append("which crop (currently Tomato pilot)")
            asks_te.append("ఏ పంట (ప్రస్తుతం టమాటా పైలట్)")
        if "quantity" in missing:
            asks_en.append("quantity in kg or quintals")
            asks_te.append("పరిమాణం (కిలోలు లేదా క్వింటాళ్లలో)")
        if "location" in missing:
            asks_en.append("your village or mandal (e.g., Ghatkesar)")
            asks_te.append("మీ గ్రామం లేదా మండలం (ఉదా: ఘట్కేసర్)")
        return {
            "status": "needs_info",
            "language": lang,
            "extracted": ext,
            "missing_fields": missing,
            "reply_en": f"I understood what you shared so far. To calculate net returns across nearby markets, please also tell me: {', '.join(asks_en)}.",
            "reply_te": f"మీరు చెప్పిన వివరాలు నమోదు చేసుకున్నాను. నికర లాభం లెక్కించడానికి దయచేసి ఇవి కూడా చెప్పండి: {', '.join(asks_te)}.",
            "suggestions": [
                "500 kg tomatoes from Ghatkesar",
                "1000 kg tomatoes, Ghatkesar, good quality",
                "ఘట్కేసర్ నుండి 500 కిలోల టమాటాలు",
            ],
            "recommendation": None,
        }

    qty_kg = ext["quantity"] * 100 if ext["unit"] == "quintal" else ext["quantity"]
    if not ext.get("vehicle_id"):
        ext["vehicle_id"] = pick_best_vehicle_for_quantity(qty_kg)

    rec = compare_markets_detailed(
        origin_lat=ext["lat"],
        origin_lng=ext["lng"],
        quantity=ext["quantity"],
        unit=ext["unit"],
        quality=ext["quality"],
        waiting_days=ext.get("waiting_days", 0),
        vehicle_id=ext["vehicle_id"],
        use_sample_assumptions=use_sample_assumptions,
    )

    rec_id = save_recommendation_record(
        session_id=session_id,
        payload=rec,
        meta={
            "crop": ext["crop"],
            "quantity": ext["quantity"],
            "unit": ext["unit"],
            "village": ext["village"],
            "quality": ext["quality"],
            "vehicle_id": ext["vehicle_id"],
            "source": "assistant_chat",
        },
    )
    rec["history_id"] = rec_id

    best = next((m for m in rec["markets"] if m["market_id"] == rec["best_market_id"]), None)
    runner = next((m for m in rec["markets"] if m["market_id"] == rec["runner_up_market_id"]), None)

    if not best:
        if rec["data_mode"] == "unavailable":
            en = "Live official AGMARKNET tomato prices could not be retrieved right now. Please check your connection or try again shortly."
            te = "ప్రస్తుతం అధికారిక AGMARKNET టమాటా ధరలను తీసుకురాలేకపోయాము. కొద్దిసేపటి తర్వాత మళ్లీ ప్రయత్నించండి."
        else:
            en = "No eligible nearby market with a valid road route and positive net return was found within the distance limit. Try increasing the max distance in Market Comparison."
            te = "దూరం పరిమితిలో రోడ్డు రూట్ మరియు లాభం ఉన్న సమీప మార్కెట్ దొరకలేదు. ధరల పోలికలో గరిష్ట దూరాన్ని పెంచి చూడండి."
        return {
            "status": "no_recommendation",
            "language": lang,
            "extracted": ext,
            "missing_fields": [],
            "reply_en": en,
            "reply_te": te,
            "suggestions": ["Open Market Comparison", "Open Profit Calculator"],
            "recommendation": rec,
        }

    calc = best["calculation"]
    veh = calc["vehicle"]
    en_parts = [
        f"Based on live AGMARKNET prices ({best['price']['reported_date']}) for {ext['quantity']:g} {ext['unit']} of Tomato from {ext['village']} ({veh['vehicle_category']}, {veh['trips']} trip{'s' if veh['trips'] != 1 else ''}), "
        f"{best['market_name']} gives the highest estimated net return of {_inr(calc['net_return'])}."
    ]
    te_parts = [
        f"లైవ్ AGMARKNET ధరల ప్రకారం ({best['price']['reported_date']}), {ext['village']} నుండి {ext['quantity']:g} {ext['unit']} టమాటాలకు ({veh['trips']} ట్రిప్), "
        f"{best['market_name']}లో అంచనా నికర ఆదాయం {_inr(calc['net_return'])}."
    ]
    if best["route"]["distance_km"] is not None:
        en_parts.append(f"Road distance: {best['route']['distance_km']} km (~{round(best['route']['duration_minutes'])} min). Modal price: {_inr(best['price']['modal_price'])}/quintal ({best['price']['variety']}/{best['price']['grade']}). Est. transport: {_inr(calc['transport_cost'])}.")
        te_parts.append(f"రోడ్డు దూరం: {best['route']['distance_km']} కి.మీ (~{round(best['route']['duration_minutes'])} నిమి). మోడల్ ధర: {_inr(best['price']['modal_price'])}/క్వింటాల్. అంచనా రవాణా: {_inr(calc['transport_cost'])}.")
    if runner:
        if rec["near_tie"]:
            en_parts.append(f"Near-tie alert: {runner['market_name']} is within {_inr(rec['difference'])} ({_inr(runner['calculation']['net_return'])}). Confirm current mandi rate before deciding.")
            te_parts.append(f"దాదాపు సమానం: {runner['market_name']} కూడా దగ్గరగా ఉంది ({_inr(runner['calculation']['net_return'])}, తేడా {_inr(rec['difference'])}). వెళ్లే ముందు ధర నిర్ధారించుకోండి.")
        else:
            en_parts.append(f"Runner-up: {runner['market_name']} ({_inr(runner['calculation']['net_return'])}, {_inr(rec['difference'])} lower).")
            te_parts.append(f"రెండవ ఎంపిక: {runner['market_name']} ({_inr(runner['calculation']['net_return'])}, తేడా {_inr(rec['difference'])}).")
    en_parts.append("Prices are official indicative rates — confirm at the mandi before travelling.")
    te_parts.append("ధరలు అధికారిక సూచనా ధరలే — వెళ్లే ముందు మార్కెట్‌లో నిర్ధారించుకోండి.")

    return {
        "status": "recommended",
        "language": lang,
        "extracted": ext,
        "missing_fields": [],
        "reply_en": " ".join(en_parts),
        "reply_te": " ".join(te_parts),
        "suggestions": [
            "Compare with Mini truck",
            "What if I wait 2 days?",
            "Open Profit Calculator",
        ],
        "recommendation": rec,
    }
