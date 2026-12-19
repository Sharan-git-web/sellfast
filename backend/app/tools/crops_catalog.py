"""Generator & loader for the centralized 60-crop Telangana/South India master catalogue.

Defines all 60 crops across 4 categories (Vegetables, Fruits, Grains & Cereals, Pulses & Oilseeds)
with English & Telugu names, varieties, units, shelf life, perishability, realistic price bands,
storage requirements, suitable vehicles, grades, and bilingual aliases.

Run standalone:
  cd backend && .venv/Scripts/python.exe -m app.tools.seed_multicrop
"""
from __future__ import annotations
import json
from pathlib import Path

# Tuple format per crop:
# (crop_id, english_name, telugu_name, category, varieties, shelf_life_days, perishability,
#  spoilage_rate, storage_cost_qtl_day, packaging_qtl, handling_qtl, temp_sens,
#  storage_req, vehicles, grades, modal_min, modal_max, aliases)

V_ALL = ["VC01", "VC02", "VC03", "VC04", "VC05"]
V_LIGHT = ["VC01", "VC02", "VC03"]
V_MED = ["VC02", "VC03", "VC04", "VC05"]
V_BULK = ["VC03", "VC04", "VC05"]

G_VEG = ["Grade A", "FAQ", "Local"]
G_FRUIT = ["Grade A", "Grade B", "FAQ"]
G_GRAIN = ["FAQ", "Grade A", "Common"]

RAW_CROPS = [
    # --- A. VEGETABLES (30) ---
    ("tomato", "Tomato", "టమాటా", "Vegetables", ["Local", "Deshi", "Hybrid", "Arka Rakshak"], 4, "very_high", 0.05, 8.0, 25.0, 6.0, "high", "Cool ventilated crates (12-15°C)", V_LIGHT, G_VEG, 1200, 2600, ["tomato", "tomatoes", "tamatar", "టమాట", "టొమాట", "టమాటాలు"]),
    ("onion", "Onion", "ఉల్లిపాయ", "Vegetables", ["Bellary Red", "Nasik Red", "Local"], 30, "low", 0.015, 2.0, 15.0, 5.0, "low", "Dry aerated gunny bags", V_ALL, G_VEG, 1600, 3400, ["onion", "onions", "pyaz", "ఉల్లి", "ఉల్లిపాయ", "ఉల్లిపాయలు"]),
    ("potato", "Potato", "బంగాళాదుంప", "Vegetables", ["Kufri Jyoti", "Kufri Pukhraj", "Local"], 25, "low", 0.02, 2.5, 15.0, 5.0, "medium", "Cool dark dry storage (4-10°C)", V_ALL, G_VEG, 1400, 2800, ["potato", "potatoes", "aloo", "బంగాళాదుంప", "ఆలూ", "ఆలుగడ్డ"]),
    ("brinjal", "Brinjal", "వంకాయ", "Vegetables", ["Bhagyamathi", "Purple Round", "Local Green"], 5, "high", 0.04, 7.0, 20.0, 6.0, "medium", "Shaded perforated crates", V_LIGHT, G_VEG, 1500, 3200, ["brinjal", "eggplant", "aubergine", "వంకాయ", "వంకాయలు"]),
    ("green_chilli", "Green Chilli", "పచ్చిమిర్చి", "Vegetables", ["Guntur Sannam", "Teja", "Local"], 5, "high", 0.04, 8.0, 22.0, 7.0, "high", "Mesh bags, cool shaded transit", V_LIGHT, G_VEG, 2800, 5600, ["green chilli", "green chili", "chilli", "mirchi", "పచ్చిమిర్చి", "మిర్చి"]),
    ("red_chilli", "Red Chilli", "ఎండుమిర్చి", "Vegetables", ["Teja", "Byadagi", "Guntur 334"], 180, "very_low", 0.005, 1.5, 18.0, 6.0, "low", "Dry sealed jute bags / cold store", V_MED, G_GRAIN, 12000, 19500, ["red chilli", "dry chilli", "ఎండుమిర్చి", "ఎర్ర మిర్చి"]),
    ("cabbage", "Cabbage", "క్యాబేజీ", "Vegetables", ["Golden Acre", "Green Express", "Hybrid"], 7, "medium", 0.03, 5.0, 12.0, 5.0, "medium", "Cool ventilated sacks", V_ALL, G_VEG, 900, 2100, ["cabbage", "క్యాబేజీ", "గోబీ"]),
    ("cauliflower", "Cauliflower", "కాలిఫ్లవర్", "Vegetables", ["Snowball", "Pusa Katki", "Hybrid"], 5, "high", 0.045, 7.0, 18.0, 6.0, "high", "Leaf-wrapped crates, cool storage", V_LIGHT, G_VEG, 1300, 2900, ["cauliflower", "కాలిఫ్లవర్", "పువ్వు గోబీ"]),
    ("carrot", "Carrot", "క్యారెట్", "Vegetables", ["Ooty", "Nantes", "Local Red"], 10, "medium", 0.025, 4.5, 16.0, 5.0, "medium", "Cool damp-free crates", V_ALL, G_VEG, 2000, 4200, ["carrot", "carrots", "క్యారెట్"]),
    ("radish", "Radish", "ముల్లంగి", "Vegetables", ["Pusa Chetki", "Japanese White", "Local"], 5, "high", 0.04, 6.0, 14.0, 5.0, "medium", "Shaded cool sacks", V_LIGHT, G_VEG, 1000, 2400, ["radish", "mooli", "ముల్లంగి"]),
    ("bhendi", "Bhendi (Okra)", "బెండకాయ", "Vegetables", ["Arka Anamika", "Parbhani Kranti", "Hybrid"], 3, "very_high", 0.06, 9.0, 20.0, 6.0, "high", "Ventilated baskets, quick morning sale", V_LIGHT, G_VEG, 1800, 3800, ["bhendi", "bhindi", "okra", "ladies finger", "బెండ", "బెండకాయ"]),
    ("bitter_gourd", "Bitter Gourd", "కాకరకాయ", "Vegetables", ["Coimbatore Long", "Hybrid Green", "Local"], 5, "high", 0.045, 7.0, 18.0, 6.0, "medium", "Cool shaded crates", V_LIGHT, G_VEG, 2200, 4400, ["bitter gourd", "karela", "కాకర", "కాకరకాయ"]),
    ("bottle_gourd", "Bottle Gourd", "సొరకాయ", "Vegetables", ["Pusa Naveen", "Warangal Local", "Hybrid"], 7, "medium", 0.03, 4.0, 12.0, 5.0, "medium", "Shaded stacking with padding", V_ALL, G_VEG, 900, 2200, ["bottle gourd", "lauki", "sorakaya", "సొరకాయ", "ఆనపకాయ"]),
    ("ridge_gourd", "Ridge Gourd", "బీరకాయ", "Vegetables", ["Pusa Nasdar", "Arka Sumeet", "Local"], 4, "high", 0.05, 7.0, 18.0, 6.0, "high", "Soft-lined crates, avoid bruising", V_LIGHT, G_VEG, 1800, 3800, ["ridge gourd", "beerakaya", "బీరకాయ"]),
    ("snake_gourd", "Snake Gourd", "పొట్లకాయ", "Vegetables", ["CO-2", "Local Long", "Hybrid"], 4, "high", 0.045, 6.5, 16.0, 6.0, "high", "Shaded trays, same/next-day sale", V_LIGHT, G_VEG, 1600, 3400, ["snake gourd", "potlakaya", "పొట్లకాయ"]),
    ("pumpkin", "Pumpkin", "గుమ్మడికాయ", "Vegetables", ["Arka Suryamukhi", "Local Orange", "Ash"], 30, "low", 0.015, 2.0, 8.0, 5.0, "low", "Dry floor stacking, shaded", V_ALL, G_VEG, 800, 1800, ["pumpkin", "gummadikaya", "గుమ్మడి", "గుమ్మడికాయ"]),
    ("cucumber", "Cucumber", "దోసకాయ", "Vegetables", ["Yellow Dosakaya", "Green Salad", "Hybrid"], 5, "high", 0.04, 6.0, 14.0, 5.0, "medium", "Cool shaded crates", V_LIGHT, G_VEG, 1200, 2800, ["cucumber", "dosakaya", "దోసకాయ", "కీర"]),
    ("beans", "Beans", "బీన్స్", "Vegetables", ["French Beans", "Broad Beans", "Local"], 4, "high", 0.05, 8.0, 20.0, 6.0, "high", "Breathable bags, cool storage", V_LIGHT, G_VEG, 2600, 5200, ["beans", "french beans", "బీన్స్", "చిక్కుడు"]),
    ("drumstick", "Drumstick", "మునగకాయ", "Vegetables", ["PKM-1", "PKM-2", "Local"], 6, "medium", 0.035, 5.5, 15.0, 5.0, "medium", "Bundled moist jute wrap", V_LIGHT, G_VEG, 2500, 5500, ["drumstick", "moringa", "munagakaya", "మునగ", "మునగకాయ"]),
    ("spinach", "Spinach", "పాలకూర", "Vegetables", ["All Green", "Palak Local", "Hybrid"], 2, "very_high", 0.09, 12.0, 22.0, 8.0, "very_high", "Moist shade, immediate morning sale", V_LIGHT, G_VEG, 1000, 2600, ["spinach", "palak", "palakura", "పాలకూర"]),
    ("amaranthus", "Amaranthus", "తోటకూర", "Vegetables", ["Red Thotakura", "Green Thotakura", "Local"], 2, "very_high", 0.09, 12.0, 22.0, 8.0, "very_high", "Cool misted bundles, same-day sale", V_LIGHT, G_VEG, 900, 2400, ["amaranthus", "thotakura", "తోటకూర"]),
    ("coriander_leaves", "Coriander Leaves", "కొత్తిమీర", "Vegetables", ["Local Aromatic", "Hybrid"], 2, "very_high", 0.10, 14.0, 25.0, 9.0, "very_high", "Chilled damp cloth wraps, same-day", V_LIGHT, G_VEG, 1500, 4200, ["coriander", "coriander leaves", "cilantro", "dhaniya", "కొత్తిమీర"]),
    ("capsicum", "Capsicum", "క్యాప్సికమ్", "Vegetables", ["Green Bell", "Red Bell", "Yellow Bell"], 6, "high", 0.04, 8.0, 24.0, 6.0, "high", "Corrugated cartons (7-10°C)", V_LIGHT, G_VEG, 2800, 6000, ["capsicum", "bell pepper", "shimla mirch", "క్యాప్సికమ్"]),
    ("beetroot", "Beetroot", "బీట్‌రూట్", "Vegetables", ["Detroit Dark Red", "Ruby Queen", "Local"], 14, "low", 0.02, 3.5, 14.0, 5.0, "low", "Dry aerated sacks", V_ALL, G_VEG, 1600, 3200, ["beetroot", "beet", "బీట్‌రూట్", "బీట్రూట్"]),
    ("sweet_potato", "Sweet Potato", "చిలగడదుంప", "Vegetables", ["Pusa Safed", "Local Red", "Hybrid"], 20, "low", 0.02, 2.5, 12.0, 5.0, "low", "Dry cool ventilated store", V_ALL, G_VEG, 1500, 3000, ["sweet potato", "chilagadadumpa", "చిలగడదుంప", "గెనుసు గడ్డ"]),
    ("garlic", "Garlic", "వెల్లుల్లి", "Vegetables", ["Yamuna Safed", "Ooty", "Local"], 120, "very_low", 0.01, 2.0, 16.0, 6.0, "low", "Mesh bags, dry airy warehouse", V_MED, G_GRAIN, 6500, 13000, ["garlic", "lahsun", "vellulli", "వెల్లుల్లి", "తెల్ల ఉల్లి"]),
    ("ginger", "Ginger", "అల్లం", "Vegetables", ["Nadia", "Maran", "Local Fresh"], 45, "low", 0.015, 3.0, 18.0, 6.0, "low", "Dry shaded crates / cool store", V_ALL, G_VEG, 5500, 11000, ["ginger", "adrak", "allam", "అల్లం"]),
    ("green_peas", "Green Peas", "పచ్చి బఠానీ", "Vegetables", ["Arkel", "Azad P-1", "Hybrid"], 4, "high", 0.05, 8.5, 22.0, 6.0, "high", "Cool breathable bags", V_LIGHT, G_VEG, 3200, 6500, ["green peas", "peas", "matar", "బఠానీ", "పచ్చి బఠానీ"]),
    ("cluster_beans", "Cluster Beans", "గోరుచిక్కుడు", "Vegetables", ["Pusa Navbahar", "Local", "Hybrid"], 4, "high", 0.045, 7.0, 18.0, 6.0, "high", "Shaded perforated sacks", V_LIGHT, G_VEG, 2000, 4200, ["cluster beans", "guar", "goruchikkudu", "గోరుచిక్కుడు"]),
    ("ivy_gourd", "Ivy Gourd", "దొండకాయ", "Vegetables", ["Indira Kundru", "Local", "Hybrid"], 5, "high", 0.045, 6.5, 16.0, 6.0, "medium", "Ventilated baskets, cool transit", V_LIGHT, G_VEG, 1800, 3800, ["ivy gourd", "tindora", "dondakaya", "దొండ", "దొండకాయ"]),

    # --- B. FRUITS (15) ---
    ("mango", "Mango", "మామిడి", "Fruits", ["Banganapalli", "Totapuri", "Dasheri", "Himayat"], 7, "high", 0.05, 10.0, 35.0, 8.0, "high", "Cushioned cardboard cartons (13°C)", V_ALL, G_FRUIT, 3500, 8500, ["mango", "mangoes", "mamidi", "మామిడి", "మామిడికాయ"]),
    ("banana", "Banana", "అరటి", "Fruits", ["Grand Naine", "Robusta", "Karpura Chakkarakeli"], 4, "very_high", 0.06, 9.0, 22.0, 7.0, "high", "Padded crates, avoid heat buildup", V_ALL, G_FRUIT, 1400, 3200, ["banana", "bananas", "arati", "అరటి", "అరటిపండు"]),
    ("papaya", "Papaya", "బొప్పాయి", "Fruits", ["Red Lady", "Taiwan 786", "Local"], 5, "very_high", 0.065, 10.0, 30.0, 7.0, "high", "Foam-sleeved cartons", V_LIGHT, G_FRUIT, 1200, 2800, ["papaya", "boppayi", "బొప్పాయి"]),
    ("watermelon", "Watermelon", "పుచ్చకాయ", "Fruits", ["Sugar Baby", "Kiran", "Namdhari"], 12, "medium", 0.03, 3.0, 10.0, 6.0, "medium", "Straw-lined truck floor, shaded", V_MED, G_FRUIT, 700, 1800, ["watermelon", "puchakaya", "పుచ్చ", "పుచ్చకాయ"]),
    ("muskmelon", "Muskmelon", "కర్బూజా", "Fruits", ["Hara Madhu", "Kundan", "Hybrid"], 6, "high", 0.05, 7.0, 22.0, 6.0, "high", "Cushioned crates, cool shade", V_LIGHT, G_FRUIT, 1400, 3200, ["muskmelon", "cantaloupe", "kharbuja", "కర్బూజా"]),
    ("guava", "Guava", "జామ", "Fruits", ["Allahabad Safeda", "Taiwan Pink", "L-49"], 5, "high", 0.05, 8.0, 25.0, 6.0, "high", "Paper-lined baskets", V_LIGHT, G_FRUIT, 2200, 4800, ["guava", "jama", "జామ", "జామకాయ"]),
    ("pomegranate", "Pomegranate", "దానిమ్మ", "Fruits", ["Bhagwa", "Ganesh", "Arakta"], 14, "low", 0.025, 6.0, 35.0, 7.0, "medium", "Ventilated cartons (5-7°C)", V_LIGHT, G_FRUIT, 6500, 12500, ["pomegranate", "anar", "danima", "దానిమ్మ"]),
    ("sweet_lime", "Sweet Lime", "బత్తాయి", "Fruits", ["Sathgudi", "Mosambi", "Local"], 15, "low", 0.02, 4.0, 18.0, 6.0, "low", "Dry aerated crates / bags", V_ALL, G_FRUIT, 2400, 4800, ["sweet lime", "mosambi", "sathgudi", "bathayi", "బత్తాయి", "మొసంబి"]),
    ("orange", "Orange", "నారింజ", "Fruits", ["Nagpur", "Kinnow", "Coorg"], 12, "medium", 0.025, 5.0, 24.0, 6.0, "medium", "Ventilated crates (4-8°C)", V_ALL, G_FRUIT, 2800, 5600, ["orange", "oranges", "narinja", "నారింజ", "సంత్రా"]),
    ("grapes", "Grapes", "ద్రాక్ష", "Fruits", ["Thompson Seedless", "Sharad", "Local"], 5, "very_high", 0.06, 12.0, 40.0, 8.0, "very_high", "Cold chain / cushioned boxes (0-2°C)", V_LIGHT, G_FRUIT, 4200, 9200, ["grapes", "grape", "draksha", "ద్రాక్ష"]),
    ("sapota", "Sapota", "సపోటా", "Fruits", ["Cricket Ball", "Kalipatti", "PKM-1"], 5, "high", 0.055, 8.0, 24.0, 6.0, "high", "Cushioned cartons, avoid crushing", V_LIGHT, G_FRUIT, 2200, 4600, ["sapota", "chikoo", "chiku", "సపోటా"]),
    ("pineapple", "Pineapple", "అనాస", "Fruits", ["Kew", "Queen", "Mauritius"], 10, "medium", 0.03, 5.0, 20.0, 6.0, "medium", "Upright ventilated stacking", V_MED, G_FRUIT, 2400, 4800, ["pineapple", "ananas", "అనాస", "అనాసపండు"]),
    ("custard_apple", "Custard Apple", "సీతాఫలం", "Fruits", ["Balanagar", "NMK-1", "Local"], 4, "very_high", 0.07, 10.0, 32.0, 8.0, "high", "Single-layer cushioned trays", V_LIGHT, G_FRUIT, 3500, 7500, ["custard apple", "sitaphal", "seethaphalam", "సీతాఫలం"]),
    ("lemon", "Lemon", "నిమ్మకాయ", "Fruits", ["Balaji", "Kagzi", "Local"], 18, "low", 0.02, 3.5, 18.0, 5.0, "low", "Dry aerated gunny bags", V_ALL, G_FRUIT, 3000, 6800, ["lemon", "lime", "nimbu", "nimmakaya", "నిమ్మ", "నిమ్మకాయ"]),
    ("jackfruit", "Jackfruit", "పనసకాయ", "Fruits", ["Local Tender", "Ripe Varikka", "Koozha"], 7, "medium", 0.03, 4.0, 12.0, 7.0, "low", "Shaded open-floor loading", V_MED, G_FRUIT, 1200, 2800, ["jackfruit", "panasakaya", "పనస", "పనసకాయ"]),

    # --- C. GRAINS & CEREALS (7) ---
    ("paddy", "Paddy", "వరి / ధాన్యం", "Grains and Cereals", ["BPT 5204", "RNR 15048", "MTU 1010", "Sona Masoori"], 365, "very_low", 0.005, 0.8, 12.0, 5.0, "low", "Dry gunny bags, moisture <14%", V_BULK, G_GRAIN, 2100, 2650, ["paddy", "rice", "dhan", "vari", "వరి", "ధాన్యం"]),
    ("maize", "Maize", "మొక్కజొన్న", "Grains and Cereals", ["DHM 117", "Pioneer Hybrid", "Local"], 270, "very_low", 0.006, 0.8, 12.0, 5.0, "low", "Dry aerated godown bags", V_BULK, G_GRAIN, 1900, 2450, ["maize", "corn", "makka", "మొక్కజొన్న"]),
    ("jowar", "Jowar", "జొన్నలు", "Grains and Cereals", ["Maldandi", "CSH 16", "Local White"], 300, "very_low", 0.005, 0.8, 12.0, 5.0, "low", "Moisture-proof dry bags", V_BULK, G_GRAIN, 2900, 3900, ["jowar", "jonnalu", "జొన్న", "జొన్నలు"]),
    ("bajra", "Bajra", "సజ్జలు", "Grains and Cereals", ["ICTP 8203", "Hybrid", "Local"], 240, "very_low", 0.006, 0.8, 12.0, 5.0, "low", "Dry sealed jute bags", V_BULK, G_GRAIN, 2200, 2900, ["bajra", "pearl millet", "sajjalu", "సజ్జ", "సజ్జలు"]),
    ("ragi", "Ragi", "రాగులు", "Grains and Cereals", ["GPU 28", "VR 847", "Local"], 365, "very_low", 0.004, 0.7, 12.0, 5.0, "low", "Dry cool godown storage", V_BULK, G_GRAIN, 3600, 4600, ["ragi", "finger millet", "ragulu", "రాగి", "రాగులు"]),
    ("wheat", "Wheat", "గోధుమలు", "Grains and Cereals", ["HD 2967", "Lokwan", "Sharbati"], 365, "very_low", 0.005, 0.8, 12.0, 5.0, "low", "Dry pest-free godown bags", V_BULK, G_GRAIN, 2275, 2950, ["wheat", "gehu", "godhumalu", "గోధుమ", "గోధుమలు"]),
    ("sorghum", "Sorghum", "మల్టీ-గ్రెయిన్ జొన్న", "Grains and Cereals", ["CSV 20", "Red Sorghum", "Yellow Sorghum"], 300, "very_low", 0.005, 0.8, 12.0, 5.0, "low", "Dry aerated gunny bags", V_BULK, G_GRAIN, 2800, 3700, ["sorghum", "sweet sorghum", "ఎర్ర జొన్న"]),

    # --- D. PULSES & OILSEEDS (8) ---
    ("red_gram", "Red Gram (Tur Dal)", "కందులు", "Pulses and Oilseeds", ["PRG 176", "Asha", "TS3R"], 365, "very_low", 0.004, 1.0, 14.0, 5.0, "low", "Dry sealed jute/PP bags", V_BULK, G_GRAIN, 6800, 8800, ["red gram", "tur dal", "toor", "pigeon pea", "kandulu", "కందులు", "కందిపప్పు"]),
    ("green_gram", "Green Gram", "పెసలు", "Pulses and Oilseeds", ["WGG 42", "MGG 295", "Local"], 365, "very_low", 0.004, 1.0, 14.0, 5.0, "low", "Dry moisture-free bags", V_BULK, G_GRAIN, 7400, 9200, ["green gram", "moong", "pesalu", "పెసలు", "పెసరపప్పు"]),
    ("black_gram", "Black Gram", "మినుములు", "Pulses and Oilseeds", ["PU 31", "LBG 752", "Local"], 365, "very_low", 0.004, 1.0, 14.0, 5.0, "low", "Dry pest-free godown bags", V_BULK, G_GRAIN, 6900, 8900, ["black gram", "urad", "minumulu", "మినుములు", "మినపప్పు"]),
    ("bengal_gram", "Bengal Gram", "శనగలు", "Pulses and Oilseeds", ["JG 11", "NBeG 3", "Local"], 365, "very_low", 0.004, 1.0, 14.0, 5.0, "low", "Dry aerated jute bags", V_BULK, G_GRAIN, 5200, 6800, ["bengal gram", "chana", "chickpea", "sanagalu", "శనగ", "శనగలు"]),
    ("groundnut", "Groundnut", "వేరుశనగ", "Pulses and Oilseeds", ["K-6", "TAG-24", "Dharani"], 240, "very_low", 0.008, 1.2, 15.0, 5.0, "low", "Dry ventilated pods storage", V_MED, G_GRAIN, 5800, 7400, ["groundnut", "peanut", "verusanaga", "వేరుశనగ", "పల్లీలు"]),
    ("soybean", "Soybean", "సోయాబీన్", "Pulses and Oilseeds", ["JS 335", "NRC 86", "Local"], 270, "very_low", 0.006, 1.0, 14.0, 5.0, "low", "Dry moisture-controlled bags (<10%)", V_BULK, G_GRAIN, 4200, 5400, ["soybean", "soya", "soyabean", "సోయా", "సోయాబీన్"]),
    ("sesame", "Sesame", "నువ్వులు", "Pulses and Oilseeds", ["Swetha Til", "YLM-66", "Black Til"], 365, "very_low", 0.004, 1.2, 18.0, 5.0, "low", "Airtight dry gunny/PP bags", V_MED, G_GRAIN, 11500, 15800, ["sesame", "til", "nuvvulu", "నువ్వులు"]),
    ("sunflower", "Sunflower", "పొద్దుతిరుగుడు", "Pulses and Oilseeds", ["KBSH-44", "Hybrid", "Local"], 240, "very_low", 0.006, 1.1, 14.0, 5.0, "low", "Dry ventilated seed storage", V_BULK, G_GRAIN, 5600, 7100, ["sunflower", "poddutirugudu", "పొద్దుతిరుగుడు"]),
]


def build_crops_master() -> list[dict]:
    out = []
    for row in RAW_CROPS:
        (cid, en, te, cat, vars_, shelf_days, perish, spoil, stor_qtl, pack_qtl,
         hand_qtl, temp_s, stor_req, vehs, grades, pmin, pmax, aliases) = row
        out.append({
            "crop_id": cid,
            "english_name": en,
            "telugu_name": te,
            "category": cat,
            "common_varieties": vars_,
            "standard_unit": "Rs/Quintal",
            "kg_per_unit": 100.0,
            "shelf_life_days": shelf_days,
            "shelf_life_category": "short" if shelf_days <= 5 else ("medium" if shelf_days <= 18 else "long"),
            "perishability": perish,
            "default_spoilage_rate": spoil,
            "storage_cost_per_quintal_day": stor_qtl,
            "packaging_cost_per_quintal": pack_qtl,
            "handling_cost_per_quintal": hand_qtl,
            "temperature_sensitivity": temp_s,
            "storage_requirements": stor_req,
            "suitable_vehicles": vehs,
            "quality_grades": grades,
            "price_band_min": pmin,
            "price_band_max": pmax,
            "aliases": aliases,
            "is_active": True,
        })
    return out


if __name__ == "__main__":
    crops = build_crops_master()
    assert len(crops) == 60, f"Expected 60 crops, got {len(crops)}"
    out_path = Path(__file__).resolve().parent.parent / "data" / "crops_master.json"
    out_path.write_text(json.dumps(crops, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(crops)} crops to {out_path}")
