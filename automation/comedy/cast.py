"""The show's bible: one desi household ("बंटी का घर"), four named series, and what's happening in Indian homes now.

A fixed cast that always looks and sounds the same is what every Hindi/AI comedy breakout of 2025-26 has in common
(reports/Hindi comedy reels redesign.md). Each character has ONE exaggerated trait (their "game"), a catchphrase and
a few real spoken lines that set the register for the writer. Looks are parameters of the generic puppet
(cartoon/src/Puppet.tsx); voices are profiles in voice.py.
"""
from __future__ import annotations

import datetime as dt

SHOW = "बंटी का घर"

CAST = {
    "mummy": {
        "name": "मम्मी", "voice": "mummy", "color": "#c0172b",
        "look": {"body": "round", "head": "round", "skin": "#e0ac69", "hair": "bun", "hair_color": "#1b1b1b",
                 "mustache": "none", "beard": "none", "glasses": "none", "outfit": "saree", "outfit_color": "#8e1b3a",
                 "pants_color": "#e8b923", "accessory": "bindi", "eyes": "big"},
        "trait": "treats every problem as a chance to save ten rupees or to make someone wear a sweater; her logic is "
                 "airtight and completely insane",
        "catchphrase": "पैसे पेड़ पे नहीं उगते!",
        "lines": ["गीज़र कोई होटल का नहीं है, पाँच मिनट में बाहर!", "सर्दी में आइसक्रीम? पहले स्वेटर पहन, फिर सोचेंगे।",
                  "बाहर का खाना? घर में ज़हर है क्या?"],
    },
    "papa": {
        "name": "पापा", "voice": "desi_papa", "color": "#1d70b8",
        "look": {"body": "round", "head": "square", "skin": "#c68642", "hair": "receding", "hair_color": "#2b2522",
                 "mustache": "thick", "beard": "none", "glasses": "square", "outfit": "vest", "outfit_color": "#f4f1ea",
                 "pants_color": "#7a6a55", "accessory": "watch", "eyes": "normal"},
        "trait": "WhatsApp-university expert, completely certain about everything (cricket, health, money, how AC works); "
                 "never admits he was wrong",
        "catchphrase": "मैंने पहले ही बोला था",
        "lines": ["ये WhatsApp पे आया है, डॉक्टर ने खुद भेजा है।", "कोहली को मैं बचपन से जानता हूँ... TV पे।",
                  "AC 26 पे चलेगा, 24 पे बिल डबल आता है, साइंस है।"],
    },
    "dadi": {
        "name": "दादी", "voice": "dadi", "color": "#8e44ad",
        "look": {"body": "short", "head": "round", "skin": "#d4a373", "hair": "bun", "hair_color": "#e6e6e6",
                 "mustache": "none", "beard": "none", "glasses": "round", "outfit": "saree", "outfit_color": "#f4f1ea",
                 "pants_color": "#2e86de", "accessory": "none", "eyes": "small"},
        "trait": "innocent face, devastating verdicts; takes modern things literally and roasts everyone with love",
        "catchphrase": "हमारे ज़माने में...",
        "lines": ["Netflix? हमारे ज़माने में पड़ोसी का झगड़ा फ्री में आता था।", "बेटा, ये diet है या गरीबी?",
                  "इतनी selfie लेता है, शकल बदल जाएगी क्या?"],
    },
    "bunty": {
        "name": "बंटी", "voice": "young_man", "color": "#f77f00",
        "look": {"body": "thin", "head": "oval", "skin": "#e0ac69", "hair": "spiky", "hair_color": "#2b1b12",
                 "mustache": "none", "beard": "stubble", "glasses": "none", "outfit": "hoodie", "outfit_color": "#f4c430",
                 "pants_color": "#2d3e74", "accessory": "none", "eyes": "normal"},
        "trait": "22, glued to his phone, negotiates everything like a lawyer; usually the only sane one when the elders "
                 "go mad",
        "catchphrase": "बस पाँच मिनट!",
        "lines": ["मम्मी, WiFi का पासवर्ड बदलना human rights violation है।", "बस पाँच मिनट... ये आखिरी reel है, promise.",
                  "पापा, वो WhatsApp वाला डॉक्टर नहीं, meme page है।"],
    },
    "aunty": {
        "name": "खबरी आंटी", "voice": "khabri_aunty", "color": "#d62f7a",
        "look": {"body": "tall", "head": "long", "skin": "#f1c27d", "hair": "puff", "hair_color": "#3b1f12",
                 "mustache": "none", "beard": "none", "glasses": "sunglasses", "outfit": "saree", "outfit_color": "#e84393",
                 "pants_color": "#ffd23f", "accessory": "earrings", "eyes": "big"},
        "trait": "the neighbour who knows everything before it happens; every sentence is gossip or a comparison with "
                 "Sharma ji's son",
        "catchphrase": "मैंने तो सुना है...",
        "lines": ["मैंने तो सुना है, शर्मा जी का बेटा Canada में बर्तन धोता है... डॉलर में!",
                  "अरे मैं तो बस बता रही थी, मुझे क्या!", "लड़का अच्छा है, बस थोड़ा... ज़्यादा अच्छा है।"],
    },
}

# Each series is one repeatable comic game with its own way to earn a send or a comment.
SERIES = {
    "mummy_logic": {
        "label": "मम्मी लॉजिक", "pairs": [["mummy", "bunty"], ["mummy", "papa"]], "places": ["kitchen", "living_room"],
        "game": "Mummy applies her save-money / wear-a-sweater logic to a new everyday situation. Every line pushes the "
                "SAME logic one step further.",
        "button": "a reversal: the logic boomerangs on Mummy, or she breaks her own rule the moment it suits her",
    },
    "dadi_verdict": {
        "label": "दादी का वर्डिक्ट", "pairs": [["dadi", "bunty"], ["dadi", "papa"]], "places": ["living_room", "rooftop"],
        "game": "Someone shows Dadi a modern thing (an app, a diet, a gadget, a trend, a viral film dialogue). With an "
                "innocent face she gives a verdict; each verdict is bigger than the last.",
        "button": "a callback: her last verdict turns the first line against the person who showed it to her",
    },
    "ghar_ki_adalat": {
        "label": "घर की अदालत", "pairs": [["mummy", "papa"], ["bunty", "papa"], ["mummy", "bunty"], ["dadi", "mummy"]],
        "places": ["living_room"],
        "game": "Two family members argue a classic desi household debate as if they were lawyers in court (AC "
                "temperature, the TV remote, rajma vs chhole, who washes the tiffin). Each argument is more absurd.",
        "button": "NO verdict: the pressure cooker whistles, the court is adjourned, and viewers are left to decide",
    },
    "rishta": {
        "label": "रिश्ता आया है", "pairs": [["aunty", "mummy"], ["aunty", "bunty"]], "places": ["living_room", "rooftop"],
        "game": "Khabri Aunty brings a rishta for Bunty: a girl's photo and biodata, and her family. The family judges "
                "the girl's side, the girl's side judges Bunty. A serial in parts: each part is funny on its own, moves "
                "the story one step, and ends on a cliffhanger.",
        "button": "a cliffhanger line that makes people wait for the next part",
        "parts": 4,
    },
}

# ponytail: hand-written dates for Dec 2026 - Mar 2027; after that the writer falls back to the month itself.
CALENDAR = [
    ("12-16", "01-14", "peak winter: razai and geyser wars, 'thand nahi lag rahi?', sweaters; no weddings until mid-Jan"),
    ("12-24", "01-02", "New Year: party plans that never happen, resolutions dead by 2 January, year-end recaps"),
    ("01-02", "01-10", "India vs Zimbabwe ODIs on 3, 6 and 9 January: Papa the cricket expert"),
    ("01-05", "01-12", "the comedy film Golmaal 5 releases on 8 January"),
    ("01-10", "01-16", "Lohri (13 Jan) and Makar Sankranti (14-15 Jan): kites, til-gud, the neighbour's terrace"),
    ("01-15", "02-28", "wedding season is back: rishtas, 'beta tumhari kab?', shaadi buffet strategy, relatives"),
    ("01-19", "02-28", "India vs Australia Test series from 21 January: a five-day Test vs the family TV"),
    ("02-01", "02-15", "Valentine's Day (14 February, also a big wedding date)"),
    ("02-05", "03-20", "CBSE board exams from 16 February: exam-season WiFi rules, the topper cousin"),
]


def topical(today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    md = today.strftime("%m-%d")
    now = [hook for a, b, hook in CALENDAR if (a <= md <= b if a <= b else md >= a or md <= b)]
    return "; ".join(now) or f"whatever Indian families are living through in {today:%B} (season, festivals, exams, cricket)"


def bible(cid: str) -> str:
    c = CAST[cid]
    return (f"{cid} ({c['name']}): {c['trait']}. Catchphrase: \"{c['catchphrase']}\". Talks like: "
            + " / ".join(f'"{x}"' for x in c["lines"]))
