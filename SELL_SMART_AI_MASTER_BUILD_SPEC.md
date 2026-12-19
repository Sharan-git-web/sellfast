# Sell Smart AI --- Hackathon Prototype Build Specification

> **Purpose:** This document is the single source of truth for handing
> the Sell Smart AI prototype to Claude or another coding assistant.
>
> **Project type:** 8-hour hackathon MVP\
> **Domain:** Agriculture & Sustainability\
> **Original problem statement:** EPOCH ZERO 1.6 --- "Sell Smart, Not
> Fast"\
> **Pilot scope:** Tomatoes, Telugu-first experience, Ghatkesar-area
> pilot, three comparable markets\
> **Primary principle:** Help a farmer decide where to sell based on
> estimated net return---not merely the highest quoted price.

------------------------------------------------------------------------

## 1. Product overview

### 1.1 Problem statement

Farmers may accept the first available mandi price because they do not
have an easy way to compare nearby markets, understand transport and
handling costs, or estimate how much money they will actually receive
after selling. Market information may exist online, but it can be
difficult to access, interpret, or act on---particularly for farmers who
prefer speaking in their local language or are unfamiliar with
smartphone applications.

### 1.2 Proposed solution

**Sell Smart AI** is a voice-first agricultural market intelligence and
profit-comparison assistant.

A farmer speaks in Telugu (English can be an optional language),
provides crop, quantity, quality, village/location and how long the
produce can wait. The system:

1.  Understands the farmer's spoken information.
2.  Finds comparable market records for the selected crop.
3.  identifies candidate markets and their physical locations.
4.  Calculates road distance and estimated travel cost where routing
    data is available.
5.  Estimates net proceeds after transport, handling, storage and
    spoilage assumptions.
6.  Ranks the best option and runner-up.
7.  Explains the recommendation in simple Telugu audio and text.
8.  Can provide a map/directions link for smartphone users.

The first MVP should work as a browser-based voice assistant. A real
telephone number/IVR and WhatsApp Business integration are later
extensions, not blockers for the first demo.

### 1.3 Product positioning

**"Speak in your language. Compare nearby markets. Know your estimated
take-home amount before you travel."**

### 1.4 What makes it different

-   Voice-first, Telugu-first interaction rather than requiring farmers
    to navigate a complex app.
-   Compares estimated net return, not just mandi modal price.
-   Combines market-price records with road distance and transport-cost
    estimates.
-   Shows data freshness, source and uncertainty.
-   Has a future distribution path through IVR, FPOs, cooperatives and
    market service centres.

Do not claim that existing government platforms have no market discovery
or route features. The differentiator is the integrated, voice-first,
personalized net-profit decision flow.

------------------------------------------------------------------------

## 2. Scope: what to build now and what not to build

### 2.1 Hackathon MVP --- must have

-   Responsive React web application.
-   Large, simple voice interaction UI.
-   Telugu speech input where supported.
-   Telugu speech output where a Telugu voice is available.
-   Text input fallback if speech recognition fails.
-   Conversation that collects:
    -   crop (initially tomatoes only)
    -   quantity and unit (kg/quintal)
    -   quality/grade (simple options)
    -   village or PIN code
    -   how long produce can wait
-   Market records for up to three markets.
-   Market data source, report date and retrieval timestamp.
-   Road distance and estimated travel time when routing service is
    available.
-   User-editable transport rate or transport cost.
-   Deterministic net-profit calculation.
-   Ranked best option and runner-up.
-   Telugu text/audio explanation.
-   Map directions link when coordinates and route are available.
-   Clear labels for live/official, cached, stale and simulated data.

### 2.2 Nice to have if time permits

-   English/Telugu language toggle.
-   Browser location permission for smartphone users.
-   Share directions link through the device's native share sheet.
-   Simple recent-analysis history.
-   Basic operator-assisted form for FPO/mandi staff.
-   A small admin page to inspect market records and data freshness.

### 2.3 Explicitly out of scope for the 8-hour MVP

-   Production mobile app.
-   Actual telephone number and carrier-grade IVR.
-   WhatsApp Business API integration.
-   Guaranteed real-time mandi prices.
-   Live market capacity / remaining buyer demand.
-   Guaranteed transport quotes.
-   Vehicle booking, payment, farmer aggregation or logistics
    marketplace.
-   All crops, all states and every mandi.
-   Automatic agricultural advice or price predictions unsupported by
    data.

Build one complete tomato-selling journey rather than many incomplete
modules.

------------------------------------------------------------------------

## 3. User journey

### 3.1 Main farmer journey

1.  Farmer opens the web app or, in a future version, calls a phone
    number.
2.  Assistant greets the farmer in Telugu.
3.  Assistant asks: "మీ దగ్గర ఏ పంట ఉంది?" (Which crop do you have?)
4.  Farmer says tomatoes. For the MVP, accept tomato variants and
    normalize to the supported crop.
5.  Assistant asks quantity and unit.
6.  Assistant asks quality/grade.
7.  Assistant asks village, mandal or PIN code. Do not silently assume a
    location.
8.  Assistant asks how long the produce can wait.
9.  Backend retrieves matching market records for the crop and date
    range.
10. Backend resolves market locations and calculates road routes where
    possible.
11. Farmer enters or confirms transport rate/cost. Do not invent a
    vehicle quote.
12. Calculation engine estimates net proceeds for each market.
13. System ranks the options and explains the top choice and runner-up.
14. Farmer hears the answer and can view a simple result card.
15. Smartphone user can open/share directions. Basic-phone/IVR version
    later reads distance and directions aloud.

### 3.2 Example Telugu prompts

Use natural, simple Telugu. Keep each prompt short.

-   Greeting: "నమస్కారం రైతు గారు! Sell Smart కి స్వాగతం."
-   Crop: "మీ దగ్గర ఏ పంట ఉంది?"
-   Quantity: "ఎన్ని కిలోల పంట అమ్మాలి?"
-   Quality: "మీ పంట నాణ్యత ఎలా ఉంది? మంచి నాణ్యతా, సాధారణ నాణ్యతా?"
-   Location: "మీ గ్రామం పేరు లేదా పిన్ కోడ్ చెప్పండి."
-   Waiting time: "ఈ పంటను ఇంకా ఎన్ని రోజులు నిల్వ ఉంచగలరు?"
-   Confirmation: "నేను చెప్పిన వివరాలు సరైనవేనా?"
-   Data freshness warning: "ఈ మార్కెట్ ధర \[తేదీ\] నాటి సమాచారం. వెళ్లే ముందు మార్కెట్‌లో
    ధరను నిర్ధారించుకోండి."
-   Recommendation: "మా అంచనా ప్రకారం, అన్ని ఖర్చులు తీసివేసిన తర్వాత \[మార్కెట్ పేరు\]లో
    మీకు ఎక్కువ మొత్తం మిగిలే అవకాశం ఉంది."

Do not rely on speech recognition alone for important numbers, locations
or crop identity. Read the captured values back and ask the farmer to
confirm or correct them.

------------------------------------------------------------------------

## 4. System architecture

### 4.1 MVP architecture

``` text
React Web UI
  ├── Microphone input (Web Speech API where supported)
  ├── Text fallback
  ├── Browser speech output (SpeechSynthesis where Telugu voice exists)
  └── Result cards + map link
          |
          v
FastAPI Backend
  ├── Conversation/session API
  ├── Input validation and normalization
  ├── Market data adapter
  ├── Market directory/location adapter
  ├── Geocoding and routing adapter
  ├── Profit calculation engine (deterministic)
  ├── Recommendation/explanation service (LLM optional)
  └── Freshness and source metadata
          |
          v
Data sources / storage
  ├── Official market price dataset/API, if accessible
  ├── Market directory and coordinates
  ├── Supabase or local SQLite/Postgres
  └── Clearly labelled demo fixture data
```

### 4.2 Core design rule

**Never ask an LLM to invent prices, distances, transport rates or
profit values.**

-   Market prices must come from a retrieved record or clearly labelled
    demo fixture.
-   Road distance must come from a routing provider or be marked
    unavailable.
-   Transport cost must come from a user input or a sourced/clearly
    labelled assumption.
-   Net profit must be calculated by deterministic code.
-   The LLM may explain the calculated result in simple Telugu. It must
    not change the numbers.

### 4.3 Suggested technology

  -----------------------------------------------------------------------
  Layer                   Suggested option        Notes
  ----------------------- ----------------------- -----------------------
  Frontend                React + Vite            Use team's familiar
                                                  stack

  Styling                 Tailwind CSS or plain   Large controls, minimal
                          CSS                     screens

  Backend                 Python + FastAPI        Simple REST endpoints

  Database                Supabase free tier or   Avoid setup delays
                          SQLite for MVP          

  Speech input            Web Speech API          Browser/device
                                                  dependent; Telugu
                                                  support must be tested

  Speech output           SpeechSynthesis API     Depends on installed
                                                  Telugu voice

  Speech fallback         BHASHINI or Sarvam API  Check current account
                                                  access, quotas and
                                                  Telugu support

  AI explanation          Free-tier LLM API if    Optional;
                          available               template-based
                                                  explanation is valid
                                                  fallback

  Market data             AGMARKNET / data.gov.in Verify actual endpoint,
                          official dataset/API    fields, terms and
                          where accessible        freshness

  Geocoding/routing       OSM-based service or    Respect quotas and
                          map provider with free  terms
                          quota                   

  Maps link               Google Maps directions  Link is not a
                          URL                     substitute for route
                                                  calculation

  Hosting                 Vercel (frontend) +     Free tiers and
                          free backend hosting if sleep/usage limits may
                          available               apply

  Version control         GitHub                  Public repo required by
                                                  hackathon
  -----------------------------------------------------------------------

Free tiers, provider quotas, API access, regional coverage and terms can
change. Confirm current availability before depending on a provider. Do
not commit API keys to GitHub.

------------------------------------------------------------------------

## 5. Telugu voice module

### 5.1 First implementation: browser speech APIs

Speech recognition:

``` javascript
const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;

const recognition = new SpeechRecognition();
recognition.lang = "te-IN";
recognition.continuous = false;
recognition.interimResults = true;
recognition.maxAlternatives = 3;
```

Speech synthesis:

``` javascript
const utterance = new SpeechSynthesisUtterance(teluguText);
utterance.lang = "te-IN";
utterance.rate = 0.9;
window.speechSynthesis.speak(utterance);
```

Important: - `te-IN` requests Telugu; it does not guarantee that the
browser has a Telugu recognition model or voice. - Check
`SpeechRecognition` availability before using it. - Inspect
`speechSynthesis.getVoices()` and find a Telugu voice. Do not silently
use an unrelated voice and claim it is Telugu. - Provide visible text
and manual text entry if voice fails. - Ask microphone permission only
after a user action. - Use HTTPS in deployment; localhost is suitable
for development. - Provide start, stop, retry and "play response again"
controls. - Handle permission denied, no speech, network error, no
microphone and unsupported browser states. - Do not leave microphone
recording continuously.

### 5.2 Speech provider fallback

If browser speech recognition or synthesis is inadequate: - Evaluate
BHASHINI for Indian-language ASR/TTS. - Evaluate Sarvam AI for Telugu
speech recognition, text-to-speech and voice-agent capabilities. - Use
provider adapters so the application can switch providers without
rewriting the conversation logic. - Confirm free-tier availability,
account activation, request limits, audio duration limits and current
API schemas before implementation.

### 5.3 Conversation state machine

Use explicit states rather than a single `if (!crop)` check.

``` text
GREETING
  -> ASK_CROP
  -> CONFIRM_CROP
  -> ASK_QUANTITY
  -> CONFIRM_QUANTITY
  -> ASK_QUALITY
  -> ASK_LOCATION
  -> CONFIRM_LOCATION
  -> ASK_WAITING_DAYS
  -> REVIEW_DETAILS
  -> FETCH_MARKETS
  -> CALCULATE
  -> PRESENT_RECOMMENDATION
  -> ASK_FOLLOW_UP
```

Requirements: - Store answers in a structured session object. - Allow
corrections: "మార్చండి", "quantity తప్పు", etc. - If speech confidence is
low or a field is ambiguous, ask again. - Confirm numbers, units, place
names and crop before calculation. - For MVP, support tomatoes first. If
another crop is mentioned, politely explain that the pilot currently
supports tomatoes.

Example session object:

``` json
{
  "crop": "tomato",
  "quantity": 1000,
  "unit": "kg",
  "quality": "grade_a",
  "village": "Ghatkesar",
  "pin_code": null,
  "waiting_days": 2,
  "language": "te-IN"
}
```

------------------------------------------------------------------------

## 6. Market price data: AGMARKNET

### 6.1 What AGMARKNET is

AGMARKNET (Agricultural Marketing Information Network) is a national
market-information network. It is not a single physical mandi.
Individual market yards report commodity price and arrival information
through the network.

The product must use physical market records from the network, not treat
"AGMARKNET" itself as a destination.

### 6.2 Price fields to use

Common market-price fields include: - State - District - Market / mandi
name - Commodity - Variety - Grade, if available - Minimum price -
Maximum price - Modal price - Arrival quantity, if available - Price
unit - Report/arrival date

The exact schema depends on the selected dataset/API. Inspect the real
response and map fields explicitly. Do not assume every endpoint
includes every field.

### 6.3 Reporting interval and freshness

AGMARKNET information is generally reported on a daily basis, not as a
continuous live exchange feed. Market reporting may be delayed;
government information has described a reporting window of up to 48
hours.

Application freshness policy:

  -----------------------------------------------------------------------
  Record age              UI label                Recommendation
  ----------------------- ----------------------- -----------------------
  0--24 hours             Recent                  Show with report date

  24--48 hours            Delayed                 Show warning

  More than 48 hours      Stale                   Do not call it today's
                                                  price

  No matching record      Unavailable             Ask user to verify or
                                                  use labelled demo data
  -----------------------------------------------------------------------

Store both: - `reported_date`: date supplied by the source. -
`retrieved_at`: when our system fetched it.

Do not use the retrieval time as the market report date.

### 6.4 Minimum, maximum and modal price

-   Minimum: lowest reported price for the relevant reporting
    period/market record.
-   Maximum: highest reported price.
-   Modal: modal/most commonly reported price according to the dataset's
    reporting definition.

Use modal price as the default reference for the first comparison, while
showing the min/max range. Do not assume the farmer will receive the
modal price. Explain it as a reference/indicative price.

Unit conversion:

``` text
1 quintal = 100 kg
price_per_kg = price_per_quintal / 100
```

### 6.5 Data source integration plan

Investigate these in order: 1. AGMARKNET official portal:
https://agmarknet.gov.in/ 2. Open Government Data:
https://www.data.gov.in/ 3. e-NAM: https://enam.gov.in/ 4. CEDA
AGMARKNET API documentation:
https://api.ceda.ashoka.edu.in/documentation/

Implementation requirements: - Prefer an official API or downloadable
government dataset over scraping. - Check API registration, key
requirements, terms, rate limits and actual data coverage. - Filter by
commodity, state, district, market and report date. - Cache responses
and avoid repeated requests. - Keep a raw source record for
audit/debugging. - If the API is unavailable during the hackathon, use a
small fixture dataset with `is_simulated: true` and a visible "Demo
data" label. - Never mix simulated and official records without
identifying each record's origin.

### 6.6 Market data record example

``` json
{
  "source": "AGMARKNET",
  "is_simulated": false,
  "state": "Telangana",
  "district": "Example district",
  "market_name": "Example market yard",
  "commodity": "Tomato",
  "variety": "Local",
  "min_price_per_quintal": 1500,
  "max_price_per_quintal": 2500,
  "modal_price_per_quintal": 2000,
  "arrival_quantity": null,
  "price_unit": "Rs/Quintal",
  "reported_date": "YYYY-MM-DD",
  "retrieved_at": "ISO-8601 timestamp"
}
```

The values above are illustrative only, not current market data.

------------------------------------------------------------------------

## 7. Market locations, geocoding and road routes

### 7.1 Important distinction

AGMARKNET is a data network. Each mandi/market yard is a physical place.
We need to map the exact market record to its physical market-yard
location.

Do not assume that a district name or market name alone is enough to
produce an accurate route.

### 7.2 Location resolution

For smartphone users: - Request browser geolocation only after
consent. - Alternatively accept a shared location pin or village/PIN
code.

For feature-phone/voice users: - Ask for village, mandal and district. -
Ask the user to repeat/confirm the resolved place. - If multiple places
have the same name, ask a clarifying question. - Do not pretend to know
exact GPS coordinates from a village name.

### 7.3 Market directory

Maintain a `markets` table containing: - `market_id` - `market_name` -
`state` - `district` - `address` - `latitude` - `longitude` -
`agmarknet_market_code` if available - `location_source` -
`location_verified` - `last_verified_at`

For the initial Ghatkesar pilot, investigate nearby candidate markets
such as Bowenpally and Vantimamidi, but include them in the product only
after confirming: 1. Their exact physical market-yard coordinates. 2.
The matching AGMARKNET market record/code. 3. Tomato records exist for
the relevant dates. 4. The market is actually suitable for the farmer's
crop and quantity.

These are candidates, not pre-verified live market records.

### 7.4 Road routing

Use a routing provider to obtain: - Road distance in kilometres. -
Estimated travel duration. - Route geometry or directions, if
available. - Route status/error.

Do not use straight-line distance as road distance.

Potential options: - A map provider with a free developer quota. -
OpenStreetMap-based routing services, respecting public-service usage
policies and limits. - Google Maps Directions URL for opening a route in
the user's map app; this link alone does not calculate a reliable
backend route or transport price.

### 7.5 Transport cost

For a basic MVP, ask the farmer/operator for an estimated vehicle rate
or total quote.

``` text
round_trip_km = one_way_road_km * 2
estimated_transport_cost = round_trip_km * rate_per_km
```

Allow an explicit one-way/round-trip setting because transport
arrangements differ. Add tolls/loading/unloading only when known.

Never invent the transport rate. Show it as user-provided or an
assumption.

------------------------------------------------------------------------

## 8. Profit calculation engine

### 8.1 Formula

``` text
quantity_kg = normalize_quantity(quantity, unit)
saleable_quantity_kg = quantity_kg * (1 - spoilage_rate)

gross_revenue = saleable_quantity_kg * modal_price_per_kg

net_profit =
    gross_revenue
    - transport_cost
    - handling_cost
    - storage_cost
    - other_known_costs
```

Important: - If spoilage is already represented by reducing saleable
quantity, do not subtract the same spoilage loss again. - Keep each cost
separate and visible. - If a cost is unknown, show "not included" or use
a clearly labelled assumption. - Do not confuse gross revenue with
profit. - Use the same quantity, grade and units when comparing markets.

### 8.2 Example (simulated only)

Farmer has 1,000 kg of Grade A tomatoes.

  Market       Price/kg   Transport   Handling/storage   Estimated net
  ---------- ---------- ----------- ------------------ ---------------
  Market A          ₹18      ₹2,000                 ₹0         ₹16,000
  Market B          ₹22      ₹5,000                 ₹0         ₹17,000
  Market C          ₹20      ₹1,000                 ₹0         ₹19,000

These values are examples, not live prices or real recommendations. The
app should label them as simulated.

### 8.3 Ranking

-   Rank markets by calculated net proceeds.
-   Display best option and runner-up.
-   Explain why the highest price may not be the highest net return.
-   If data dates/grades/units are not comparable, do not produce a
    confident ranking.
-   If the difference between options is small relative to uncertainty,
    say the options are close and recommend verification.

------------------------------------------------------------------------

## 9. AI recommendation and Telugu explanation

### 9.1 AI's role

The AI is responsible for: - Understanding the farmer's natural-language
answers. - Asking for missing details. - Explaining the calculated
result in simple Telugu. - Explaining trade-offs and uncertainty. -
Producing a concise spoken answer.

The AI is NOT responsible for: - Inventing mandi prices. - Guessing
market locations. - Inventing travel time or transport cost. - Doing
financial arithmetic without deterministic validation. - Guaranteeing a
sale price or buyer availability.

### 9.2 Example explanation template

"మీరు ఇచ్చిన వివరాల ప్రకారం, \[మార్కెట్ పేరు\]లో అమ్మితే సుమారు ₹\[మొత్తం\] మిగిలే అవకాశం ఉంది.
ఈ మార్కెట్ దూరం \[X\] కిలోమీటర్లు. ధర \[తేదీ\] నాటి సమాచారం. రవాణా ఖర్చు \[వినియోగదారు
ఇచ్చిన/అంచనా\] వివరాల ఆధారంగా లెక్కించాం. వెళ్లే ముందు మార్కెట్‌లో ధరను నిర్ధారించుకోండి."

Use simple Telugu, short sentences and avoid technical terms.

### 9.3 Structured recommendation response

``` json
{
  "recommended_market_id": "market_c",
  "runner_up_market_id": "market_a",
  "estimated_net_proceeds": 19000,
  "currency": "INR",
  "price_reported_date": "YYYY-MM-DD",
  "data_status": "official_or_demo",
  "distance_km": 15,
  "travel_time_minutes": null,
  "transport_cost": 1000,
  "reason_te": "ఖర్చులు తీసివేసిన తర్వాత ఈ మార్కెట్‌లో ఎక్కువ మొత్తం మిగిలే అవకాశం ఉంది.",
  "caution_te": "మార్కెట్‌కు వెళ్లే ముందు ధరను నిర్ధారించుకోండి."
}
```

Illustrative schema only.

------------------------------------------------------------------------

## 10. WhatsApp and phone-call roadmap

### Phase 1: Browser voice prototype

-   Microphone button.
-   Telugu speech recognition.
-   Telugu speech synthesis.
-   Text fallback.
-   Conversation state machine.
-   Result card and map link.

### Phase 2: Better Telugu voice provider

-   Integrate BHASHINI or Sarvam adapter if browser Telugu voice is
    unavailable or poor.
-   Keep provider API keys on the backend.
-   Add timeouts and fallback.
-   Test real Telugu accents/noisy environments.

### Phase 3: Telephone IVR

-   Select a telephony provider that supports inbound calls,
    webhook/voice flow and required language/audio handling.
-   Provider receives the call and forwards audio/events to our backend.
-   Backend uses ASR, conversation engine and TTS.
-   Return audio to the call.
-   Test using a trial/credit account if available.
-   A real phone number, calling minutes and production deployment may
    not be permanently free. Do not make this a blocker for the
    hackathon demo.

### Phase 4: WhatsApp

-   Integrate WhatsApp Business Platform or an approved provider.
-   Receive voice notes through webhook.
-   Convert voice to text.
-   Reuse the same conversation and profit engine.
-   Reply with audio and a map link.
-   Requires business setup/provider approval and may incur charges. Not
    required for the MVP.

All channels must call the same backend APIs and share the same
validation and calculation logic.

------------------------------------------------------------------------

## 11. Suggested backend API endpoints

Implement only what the MVP needs.

  -----------------------------------------------------------------------------
  Method                  Endpoint                      Purpose
  ----------------------- ----------------------------- -----------------------
  GET                     `/health`                     Backend health

  POST                    `/api/session/start`          Start farmer
                                                        conversation

  POST                    `/api/session/{id}/message`   Submit recognized text

  GET                     `/api/markets`                Search/filter market
                                                        directory

  GET                     `/api/prices`                 Retrieve matching
                                                        market prices

  POST                    `/api/location/resolve`       Resolve village/PIN to
                                                        candidate location

  POST                    `/api/routes/compare`         Get road routes for
                                                        candidate markets

  POST                    `/api/recommendations`        Calculate and rank
                                                        markets

  GET                     `/api/session/{id}`           Read session state
  -----------------------------------------------------------------------------

Example request to calculate a recommendation:

``` json
{
  "crop": "tomato",
  "quantity": 1000,
  "unit": "kg",
  "quality": "grade_a",
  "origin": {
    "village": "Ghatkesar",
    "latitude": null,
    "longitude": null
  },
  "waiting_days": 2,
  "transport_rate_per_km": 25,
  "round_trip": true
}
```

Do not expose provider API keys to the browser.

------------------------------------------------------------------------

## 12. Suggested database tables

### `farmer_sessions`

-   `id`
-   `language`
-   `crop`
-   `quantity`
-   `unit`
-   `quality`
-   `village`
-   `mandal`
-   `district`
-   `origin_lat`
-   `origin_lng`
-   `waiting_days`
-   `created_at`

Do not collect farmer identity or phone number unless necessary. Use
sample data for the hackathon.

### `markets`

-   `id`
-   `market_name`
-   `state`
-   `district`
-   `address`
-   `latitude`
-   `longitude`
-   `agmarknet_market_code`
-   `location_source`
-   `location_verified`
-   `last_verified_at`

### `market_prices`

-   `id`
-   `market_id`
-   `commodity`
-   `variety`
-   `grade`
-   `min_price`
-   `max_price`
-   `modal_price`
-   `price_unit`
-   `arrival_quantity`
-   `reported_date`
-   `retrieved_at`
-   `source`
-   `is_simulated`

### `route_estimates`

-   `id`
-   `origin_lat`
-   `origin_lng`
-   `market_id`
-   `distance_km`
-   `duration_minutes`
-   `provider`
-   `retrieved_at`

### `recommendations`

-   `id`
-   `session_id`
-   `market_id`
-   `gross_revenue`
-   `transport_cost`
-   `handling_cost`
-   `storage_cost`
-   `spoilage_rate`
-   `net_proceeds`
-   `data_status`
-   `created_at`

------------------------------------------------------------------------

## 13. Minimal UI screens

Keep the interface to four views.

### Screen 1 --- Voice home

-   Sell Smart AI logo/name.
-   Telugu greeting.
-   Large microphone button.
-   Status: Ready / Listening / Processing / Speaking.
-   Text fallback input.

### Screen 2 --- Conversation

-   Simple chat bubbles.
-   Recognized Telugu transcript.
-   Assistant's next question.
-   Edit/correct answer option.
-   Replay audio button.

### Screen 3 --- Market comparison

-   Three market cards.
-   Modal price and price date.
-   Market distance and travel duration.
-   Transport cost.
-   Estimated net proceeds.
-   Source/freshness label.

### Screen 4 --- Recommendation

-   Best market.
-   Runner-up.
-   Estimated net proceeds.
-   Cost breakdown.
-   Telugu explanation.
-   Open directions button.
-   Important price verification warning.

Design: - White or very light background. - Dark green accent. - Large
readable text. - Large touch targets. - Minimal charts. - No complex
animations. - Mobile-first responsive layout.

------------------------------------------------------------------------

## 14. Eight-hour hackathon execution plan

  --------------------------------------------------------------------------------
  Time                    Work                    Deliverable
  ----------------------- ----------------------- --------------------------------
  0:00--0:30              Repo, architecture,     Running frontend/backend
                          environment             

  0:30--1:30              Telugu voice            Working voice demo
                          input/output            

  1:30--2:15              Conversation state      Crop/quantity/quality/location
                          machine                 capture

  2:15--3:15              Market data adapter     Official data or labelled
                                                  fixture data

  3:15--4:00              Market directory and    Three validated market
                          location                candidates

  4:00--5:00              Routing and profit      Distance, costs and ranking
                          engine                  

  5:00--6:00              UI integration          Complete end-to-end flow

  6:00--6:45              Testing and bug fixes   Stable demo

  6:45--7:30              Deploy and GitHub       Public repo and accessible demo
                          README                  

  7:30--8:00              Pitch/demo recording    Rehearsed presentation and
                                                  backup
  --------------------------------------------------------------------------------

If time slips, preserve this order: 1. Voice interaction. 2. Correct
deterministic profit calculation. 3. Three-market comparison using
clearly labelled data. 4. Location/directions. 5. Deployment and pitch
polish.

A polished, working prototype is better than a large unfinished
platform.

------------------------------------------------------------------------

## 15. Team task division

### Member 1 --- Frontend and voice

-   React UI.
-   Microphone interaction.
-   Telugu speech recognition/synthesis.
-   Conversation transcript.
-   Result cards and map link.

### Member 2 --- Backend and data

-   FastAPI.
-   Market price data adapter.
-   Market directory.
-   Database and freshness checks.
-   Route integration.

### Member 3 --- AI and product integration

-   Conversation state machine.
-   Telugu prompt design.
-   Profit calculation validation.
-   AI explanation.
-   End-to-end testing, pitch and demo.

For a two-person team, combine AI/backend work and share
integration/testing.

------------------------------------------------------------------------

## 16. Testing checklist

### Voice

-   [ ] Telugu input works in target browser/device.
-   [ ] Telugu output voice is actually Telugu.
-   [ ] Unsupported browser has text fallback.
-   [ ] Microphone denied state is handled.
-   [ ] Farmer can stop and retry.
-   [ ] Numbers and units are confirmed.
-   [ ] Place names are confirmed.

### Market data

-   [ ] Crop and market match.
-   [ ] Price unit is correct.
-   [ ] Report date is visible.
-   [ ] Retrieval time is stored.
-   [ ] Stale records are warned about.
-   [ ] Simulated data is visibly labelled.
-   [ ] No unsupported claim of live price.

### Location

-   [ ] Origin is confirmed.
-   [ ] Market coordinates are verified.
-   [ ] Route uses road distance, not straight-line distance.
-   [ ] Route failure is handled.
-   [ ] Map link opens the intended market.

### Profit

-   [ ] Quintal/kg conversion is correct.
-   [ ] Transport calculation is correct.
-   [ ] Spoilage is not double-counted.
-   [ ] Unknown costs are labelled.
-   [ ] Ranking is deterministic.
-   [ ] Best and runner-up are correctly selected.

### Security and reliability

-   [ ] API keys are only on backend.
-   [ ] `.env` is excluded from Git.
-   [ ] No real personal/farmer data in demo.
-   [ ] Provider errors do not crash the application.
-   [ ] A fallback demo scenario is available offline.

------------------------------------------------------------------------

## 17. Demo scenario for judges

Use a fictional farmer and clearly labelled sample data if official
records cannot be fetched.

1.  Farmer speaks in Telugu.
2.  Says they have 1,000 kg of Grade A tomatoes.
3.  Gives village/location and waiting capacity.
4.  System retrieves or loads three market records.
5.  Shows each market's price and reporting date.
6.  Resolves nearby market locations.
7.  Shows road distance and estimated travel cost.
8.  Calculates net proceeds.
9.  Recommends the best market and runner-up.
10. Speaks the explanation in Telugu.
11. Opens the map route.

Pitch line:

**"We do not simply tell farmers where tomatoes are priced higher. We
help them understand where they may take home more money after the
journey and selling costs---through a voice interface they can use in
their own language."**

------------------------------------------------------------------------

## 18. Future roadmap

### Phase 1 --- Hackathon MVP

Telugu browser voice, tomato-only flow, three markets, profit
calculation and route link.

### Phase 2 --- Real voice and language support

Robust Telugu ASR/TTS, English/Hindi toggle, noisy-environment handling
and correction flow.

### Phase 3 --- Telephone access

IVR phone number for feature-phone users, with inbound call and audio
response.

### Phase 4 --- WhatsApp access

Voice notes, spoken recommendations and map links.

### Phase 5 --- Better market intelligence

More crops, more markets, price history, arrival trends and
confidence/uncertainty estimates.

### Phase 6 --- Farmer aggregation

Group selling, shared transport, cooperative/FPO workflows and verified
logistics partners.

### Phase 7 --- Sustainability analytics

Estimated spoilage avoided, transport efficiency and food-waste
reduction indicators.

------------------------------------------------------------------------

## 19. Instructions for Claude / coding agent

Use this document as the project specification. Build the application
incrementally.

### Mandatory coding instructions

1.  First inspect the existing repository. Do not overwrite working code
    or replace the stack without a reason.
2.  If no project exists, scaffold React + Vite frontend and FastAPI
    backend.
3.  Create a clear folder structure and a README with setup
    instructions.
4.  Build Phase 1 before attempting phone calls, WhatsApp or advanced
    AI.
5.  Keep voice provider, market-data provider and routing provider
    behind separate adapter modules.
6.  Use environment variables for API keys. Include `.env.example` with
    placeholder names only.
7.  Implement deterministic calculations and unit tests before adding
    LLM explanations.
8.  Use typed/validated request and response schemas.
9.  Provide graceful fallbacks when APIs, speech recognition or Telugu
    voices are unavailable.
10. Never fabricate market prices, coordinates, road distances, travel
    times or market capacity.
11. Any simulated record must carry `is_simulated: true` and be visibly
    labelled in the UI.
12. Keep the interface mobile-first, minimal and usable by people with
    limited digital literacy.
13. Do not add authentication unless genuinely needed for the demo.
14. Do not collect real farmer personal data for the hackathon.
15. After each phase, run the app and tests, report what works and list
    remaining issues.

### Required repository structure

``` text
sell-smart-ai/
├── README.md
├── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── hooks/
│   │   └── App.jsx
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── speech/
│   │   │   ├── market_data/
│   │   │   ├── geocoding/
│   │   │   ├── routing/
│   │   │   ├── profit/
│   │   │   └── recommendation/
│   │   └── data/
│   ├── tests/
│   └── requirements.txt
└── docs/
    ├── PRODUCT_SPEC.md
    ├── API_SPEC.md
    ├── DATA_SOURCES.md
    └── DEMO_SCRIPT.md
```

If time is short, keep this as a target structure and create only the
files required for the working MVP.

### First task to execute

**Implement Phase 1 only: a responsive Telugu voice assistant in
React.**

Acceptance criteria: - User can press a large microphone button. -
Browser requests microphone permission. - Telugu speech is transcribed
where supported. - Recognized text is visible. - Assistant asks the next
question. - Telugu speech output is played when a Telugu voice is
available. - If unavailable, the assistant displays the Telugu response
and provides a clear fallback. - User can type an answer manually. -
User can stop/retry. - No paid API is required for the initial browser
prototype.

After Phase 1 works, continue to the conversation state machine, then
market data, routing and profit calculation.

------------------------------------------------------------------------

## 20. Source and verification links

Use these as starting points and verify current documentation, access
requirements and quotas before implementation.

-   EPOCH ZERO hackathon problem statement: "Sell Smart, Not Fast",
    Problem 1.6.
-   AGMARKNET: https://agmarknet.gov.in/
-   Open Government Data: https://www.data.gov.in/
-   e-NAM: https://enam.gov.in/
-   CEDA AGMARKNET API documentation:
    https://api.ceda.ashoka.edu.in/documentation/
-   BHASHINI developer documentation:
    https://bhashini-developer-portal.bhashini.co.in/docs/
-   Sarvam AI documentation: https://docs.sarvam.ai/
-   Azure Speech pricing:
    https://azure.microsoft.com/en-in/pricing/details/speech/
-   OpenStreetMap: https://www.openstreetmap.org/
-   Google Maps directions URL format: https://www.google.com/maps/dir/

**Final product rule:** Never trade trust for a flashy demo. Show where
every price came from, when it was reported, what is estimated, and what
the farmer should verify before travelling.
