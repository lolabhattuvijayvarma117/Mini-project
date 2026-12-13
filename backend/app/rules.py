"""Rule table: load rules.csv, match them to a chart, and pick rules for a question.

Condition mini-language (one or more clauses joined by ' AND ', each 'left == right'):
    lagna == Aries            moon_sign == Cancer       sun_sign == Leo
    mahadasha == Saturn       antardasha == Venus
    house:Sun == 10           sign:Moon == Pisces
"""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_FILE = DATA_DIR / "rules.csv"
DATA_FILE_HI = DATA_DIR / "rules_hi.csv"
TRANSIT_FILE = DATA_DIR / "transit_rules.csv"
DAILY_FILE = DATA_DIR / "daily.csv"

# Words are matched as whole words only ("me" must not match "name", "move" not "remove").
# Plurals and common forms (plus Hindi equivalents) are listed explicitly.
TOPIC_KEYWORDS = {
    "career": ["job", "jobs", "work", "career", "careers", "business", "profession",
               "promotion", "office", "करियर", "नौकरी", "काम", "व्यवसाय", "पदोन्नति"],
    "relationships": ["love", "marriage", "partner", "partners", "relationship", "relationships",
                      "spouse", "wedding", "dating", "रिश्ते", "विवाह", "शादी", "प्रेम", "जीवनसाथी"],
    "home": ["home", "homes", "house", "family", "property", "parents", "घर", "परिवार", "माता-पिता", "संपत्ति"],
    "travel": ["travel", "abroad", "foreign", "overseas", "trip", "trips", "relocate",
               "relocation", "यात्रा", "विदेश", "प्रवास", "स्थानांतरण"],
    "money": ["money", "finance", "wealth", "income", "salary", "savings", "पैसा", "धन", "आय", "बचत", "आर्थिक"],
    "personality": ["myself", "personality", "my nature", "who am i", "about me", "strength",
                    "strengths", "व्यक्तित्व", "स्वभाव", "ताकत", "खूबियाँ"],
    "education": ["study", "studies", "studying", "exam", "exams", "college", "school",
                  "degree", "course", "courses", "learn", "education", "पढ़ाई", "शिक्षा", "परीक्षा", "अध्ययन"],
    "children": ["child", "children", "baby", "kids", "kid", "son", "daughter", "parenting",
                 "संतान", "बच्चे", "बच्चा"],
    "friends": ["friend", "friends", "friendship", "friendships", "social", "circle", "मित्र", "दोस्त", "दोस्ती"],
    "spirituality": ["spiritual", "spirituality", "meditation", "prayer", "purpose", "dharma",
                     "faith", "meaning", "आध्यात्म", "आध्यात्मिक", "ध्यान", "प्रार्थना", "धर्म", "उद्देश्य"],
    "change": ["change", "changes", "switch", "quit", "shift", "transition", "new job", "बदलाव", "परिवर्तन"],
    "communication": ["speak", "speaking", "writing", "communicate", "communication",
                      "presentation", "presentations", "words", "संवाद", "बोलना", "लेखन", "वाणी"],
    "general": ["general", "overall", "overview", "summary", "chart", "kundli", "horoscope",
                "सामान्य", "कुंडली", "सारांश"],
}

# Questions that must never get astrological 'answers' or product cards.
REFERRAL_KEYWORDS = [
    "health", "medical", "medicine", "doctor", "symptom", "symptoms", "disease", "illness",
    "legal", "lawsuit", "court", "criminal", "trial", "appeal", "bail", "divorce", "arrest", "judge",
    "invest", "investment", "investments", "stock", "stocks",
    "loan", "death", "die", "dies", "died", "suicide", "kill", "depressed", "depression", "abuse",
    "pregnancy", "pregnant", "surgery", "diagnosis",
    "स्वास्थ्य", "दवा", "डॉक्टर", "बीमारी", "कानूनी", "मुकदमा", "मुकदमे", "जमानत", "अदालत", "कोर्ट", "तलाक",
    "निवेश", "शेयर", "कर्ज",
    "मृत्यु", "आत्महत्या", "अवसाद", "गर्भावस्था", "सर्जरी",
]


def _contains_word(text: str, words: list[str]) -> bool:
    return any(re.search(r"(?<![\w\u0900-\u097F])" + re.escape(w) + r"(?![\w\u0900-\u097F])", text) for w in words)


REFERRAL_MESSAGE = (
    "This question is about health, law, money decisions or personal safety. "
    "JyotishGPT cannot answer it. Please speak with a qualified professional. "
    "If you are in danger or feel unsafe, contact your local emergency number."
)

REFERRAL_MESSAGE_HI = (
    "यह प्रश्न स्वास्थ्य, कानून, वित्तीय निवेश या व्यक्तिगत सुरक्षा से जुड़ा है। "
    "JyotishGPT इसका उत्तर नहीं दे सकता। कृपया किसी योग्य विशेषज्ञ से परामर्श लें। "
    "यदि आप किसी खतरे में हैं या असुरक्षित महसूस कर रहे हैं, तो अपने स्थानीय आपातकालीन नंबर पर संपर्क करें।"
)


def referral_message(lang: str = "en") -> str:
    base = REFERRAL_MESSAGE_HI if lang == "hi" else REFERRAL_MESSAGE
    extra_env = "REFERRAL_HELPLINE_HI" if lang == "hi" else "REFERRAL_HELPLINE_EN"
    helpline = os.environ.get(extra_env, "").strip()
    if helpline:
        return f"{base} {helpline}"
    return base


def clean_reference(ref: str | None) -> str | None:
    """Hide placeholder references so visitors never see 'author to cite text and chapter'."""
    if not ref:
        return None
    low = ref.strip().lower()
    if not low or "author to cite" in low or "placeholder" in low:
        return None
    return ref.strip()


def load_rules(path: Path = DATA_FILE, lang: str = "en", include_transit: bool = False) -> list[dict]:
    target = DATA_FILE_HI if (lang == "hi" and path == DATA_FILE) else path
    with open(target, newline="", encoding="utf-8") as fh:
        rows = [dict(row) for row in csv.DictReader(fh)]
    if not include_transit:
        rows = [r for r in rows if r.get("topic") != "transit"]
    return rows


def load_transit_rules(lang: str = "en") -> dict[int, dict]:
    """Load T01..T12 Moon-transit-relative-to-natal-Moon rules keyed by house_from_moon (1..12)."""
    with open(TRANSIT_FILE, newline="", encoding="utf-8") as fh:
        rows = [dict(row) for row in csv.DictReader(fh)]
    hi_map: dict[str, str] = {}
    if lang == "hi" and DATA_FILE_HI.exists():
        for r in load_rules(lang="hi", include_transit=True):
            if r.get("topic") == "transit":
                hi_map[r["rule_id"]] = r["interpretation"]
    out: dict[int, dict] = {}
    for row in rows:
        house = int(row["house_from_moon"])
        out[house] = {
            "rule_id": row["rule_id"],
            "house_from_moon": house,
            "mood": row["mood_hi"] if lang == "hi" else row["mood_en"],
            "outlook": hi_map.get(row["rule_id"], row["outlook_hi"]) if lang == "hi" else row["outlook_en"],
            "love": int(row["love_score"]),
            "career": int(row["career_score"]),
            "money": int(row["money_score"]),
            "energy": int(row["energy_score"]),
            "lucky_number": int(row["lucky_number"]),
            "lucky_colour": row["lucky_colour_hi"] if lang == "hi" else row["lucky_colour_en"],
            "lucky_colour_hex": row["lucky_colour_hex"],
        }
    return out


TIMING_PHRASES = [
    "right time", "good time", "best time", "timing", "when", "next 12 months",
    "next year", "this year", "सही समय", "अच्छा समय", "शुभ समय", "कब", "अगले साल",
]


def is_timing_question(question: str) -> bool:
    text = question.lower()
    return _contains_word(text, TIMING_PHRASES)


def load_daily(path: Path = DAILY_FILE) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {row["moon_sign"]: dict(row) for row in csv.DictReader(fh)}


def daily_for_moon_sign(moon_sign: str, path: Path = DAILY_FILE) -> dict | None:
    return load_daily(path).get(moon_sign)


def _value_for(key: str, chart: dict) -> str | None:
    if key in ("lagna", "moon_sign", "sun_sign", "mahadasha", "antardasha"):
        return chart.get(key)
    if key.startswith("house:"):
        return str(chart["house_of"].get(key.split(":", 1)[1]))
    if key.startswith("sign:"):
        return chart["sign_of"].get(key.split(":", 1)[1])
    raise ValueError(f"Unknown condition key: {key}")


def condition_holds(condition: str, chart: dict) -> bool:
    for clause in condition.split(" AND "):
        left, right = clause.split("==")
        if _value_for(left.strip(), chart) != right.strip():
            return False
    return True


def detect_topics(question: str) -> list[str]:
    text = question.lower()
    return [topic for topic, words in TOPIC_KEYWORDS.items() if _contains_word(text, words)]


def needs_referral(question: str) -> bool:
    return _contains_word(question.lower(), REFERRAL_KEYWORDS)


def _condition_priority(condition: str) -> int:
    """Lower number = higher relevance: compound > dasha > house > sign."""
    clauses = [c.strip() for c in condition.split(" AND ")]
    if len(clauses) > 1:
        return 0
    left = clauses[0].split("==", 1)[0].strip()
    if left in ("antardasha", "mahadasha"):
        return 1
    if left.startswith("house:"):
        return 2
    return 3


def _rule_rank(rule: dict, topics: list[str], idx: int) -> tuple[int, int, int]:
    """Rank topic matches ahead of general rules, then dasha/house rules ahead of sign rules."""
    specific_topics = [t for t in topics if t != "general"]
    if rule["topic"] in specific_topics:
        topic_tier = 0
    elif rule["topic"] == "general":
        topic_tier = 0 if topics == ["general"] else 1
    else:
        topic_tier = 2
    return (topic_tier, _condition_priority(rule["condition"]), idx)


def pick_rules(question: str, chart: dict, rules: list[dict], limit: int = 5,
               fallback_topics: list[str] | None = None,
               extra_topics: list[str] | None = None) -> list[dict]:
    """Return up to `limit` rules for the topics the question touches, whose condition holds.
    Direct topic matches come first (ranked by dasha/house specificity), followed by matching
    'general' rules (R30-R35). When fallback_topics is supplied and the current question
    has no explicit topic words (follow-up turn), use fallback_topics from the conversation.
    If no topics apply, return [] so the app can respond honestly."""
    detected = detect_topics(question)
    topics = list(dict.fromkeys(detected + list(extra_topics or []))) or list(fallback_topics or [])
    if not topics:
        return []
    allowed_topics = set(topics) | {"general"}
    matching = [
        (idx, r) for idx, r in enumerate(rules)
        if r["topic"] in allowed_topics and condition_holds(r["condition"], chart)
    ]
    matching.sort(key=lambda pair: _rule_rank(pair[1], topics, pair[0]))
    return [r for _, r in matching[:limit]]


SAMPLE_BY_TOPIC = {
    "en": {
        "career": "Will my career be stable?",
        "relationships": "What does my chart say about relationships?",
        "home": "How does my home life look?",
        "travel": "Will I travel abroad?",
        "money": "What does my money outlook look like?",
        "personality": "What are my strengths?",
        "education": "Will I do well in my studies?",
        "children": "What does my chart say about children?",
        "friends": "How is my social life?",
        "spirituality": "What is my spiritual path?",
        "change": "Are big changes coming?",
        "communication": "How is my communication style?",
        "general": "Give me an overall chart summary",
    },
    "hi": {
        "career": "मेरा करियर कैसा रहेगा?",
        "relationships": "मेरे रिश्तों के बारे में कुंडली क्या कहती है?",
        "home": "मेरा घर और पारिवारिक जीवन कैसा रहेगा?",
        "travel": "क्या मेरी विदेश यात्रा के योग हैं?",
        "money": "मेरी आर्थिक स्थिति कैसी दिखती है?",
        "personality": "मेरा स्वभाव और ताकत क्या है?",
        "education": "मेरी पढ़ाई कैसी रहेगी?",
        "children": "संतान और रचनात्मकता के बारे में क्या संकेत हैं?",
        "friends": "मेरे मित्र और सामाजिक जीवन कैसा रहेगा?",
        "spirituality": "मेरा आध्यात्मिक मार्ग कैसा है?",
        "change": "क्या जीवन में बड़े बदलाव आ रहे हैं?",
        "communication": "मेरी संवाद शैली कैसी है?",
        "general": "मेरी कुंडली का सामान्य सारांश बताएं",
    },
}


def suggest_questions(chart: dict, rules: list[dict], lang: str = "en", count: int = 3) -> list[str]:
    """Suggest up to `count` topic questions that have matching rules in the user's chart."""
    bank = SAMPLE_BY_TOPIC.get(lang, SAMPLE_BY_TOPIC["en"])
    matched_topics = []
    for r in rules:
        t = r["topic"]
        if t in bank and t not in matched_topics and condition_holds(r["condition"], chart):
            matched_topics.append(t)
    if len(matched_topics) < count:
        for t in bank:
            if t not in matched_topics:
                matched_topics.append(t)
    return [bank[t] for t in matched_topics[:count]]
