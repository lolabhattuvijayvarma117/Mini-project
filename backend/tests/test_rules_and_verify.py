from datetime import datetime

import chart
import rules
from cities import city_info
from narrator import template_reading
from verify import GENERAL_TAG, verify_reading

ALL_RULES = rules.load_rules()
IDS = {r["rule_id"] for r in ALL_RULES}
DELHI = city_info("Delhi")
CHART = chart.calculate_chart("t", datetime(1995, 8, 15, 10, 30), DELHI)


def test_rule_file_is_well_formed():
    assert len(ALL_RULES) >= 30
    assert len(IDS) == len(ALL_RULES), "rule IDs must be unique"
    valid_topics = set(rules.TOPIC_KEYWORDS) | {"general"}
    for r in ALL_RULES:
        assert r["topic"] in valid_topics, r["rule_id"]
        for clause in r["condition"].split(" AND "):
            assert "==" in clause, r["rule_id"]
        # every condition must evaluate without raising
        rules.condition_holds(r["condition"], CHART)


def test_condition_matching():
    fake = {"lagna": "Leo", "moon_sign": "Cancer", "sun_sign": "Leo", "mahadasha": "Saturn",
            "antardasha": "Venus", "house_of": {"Sun": 10}, "sign_of": {"Moon": "Pisces"}}
    assert rules.condition_holds("lagna == Leo", fake)
    assert not rules.condition_holds("lagna == Aries", fake)
    assert rules.condition_holds("house:Sun == 10", fake)
    assert rules.condition_holds("sign:Moon == Pisces AND mahadasha == Saturn", fake)
    assert not rules.condition_holds("sign:Moon == Pisces AND mahadasha == Sun", fake)


def test_referral_questions_are_blocked():
    assert rules.needs_referral("Will my medicine for fever work?")
    assert rules.needs_referral("Should I invest in stock this year?")
    assert not rules.needs_referral("Will my career be stable?")


def test_topic_detection():
    assert "career" in rules.detect_topics("Will my job change soon?")
    assert "relationships" in rules.detect_topics("When is my marriage?")
    assert rules.detect_topics("xyz") == []


def test_pick_rules_returns_only_matching_rules():
    picked = rules.pick_rules("Will my career be stable?", CHART, ALL_RULES)
    for r in picked:
        assert rules.condition_holds(r["condition"], CHART)
    assert len(picked) <= 5


def test_every_lagna_sign_has_a_personality_rule():
    signs = chart.SIGNS
    for sign in signs:
        fake = dict(CHART, lagna=sign)
        assert any(r["topic"] == "personality" and rules.condition_holds(r["condition"], fake)
                   for r in ALL_RULES), sign


def test_unmatched_question_gets_no_generic_reading():
    # A question with no topic word must not be answered with unrelated rules.
    assert rules.pick_rules("Will I buy a car?", CHART, ALL_RULES) == []


def test_every_topic_has_rules_and_keywords():
    for topic in rules.TOPIC_KEYWORDS:
        assert any(r["topic"] == topic for r in ALL_RULES), topic
    assert len(ALL_RULES) >= 60


def test_new_topics_are_detected():
    assert "education" in rules.detect_topics("Will I pass my exams?")
    assert "children" in rules.detect_topics("When will we have children?")
    assert "friends" in rules.detect_topics("Are my friends loyal?")
    assert "spirituality" in rules.detect_topics("What is my dharma?")
    assert "change" in rules.detect_topics("Should I switch jobs?")
    assert "communication" in rules.detect_topics("How is my speaking style?")


def test_verifier_removes_unknown_ids_and_tags_general():
    sentences = [
        {"text": "A real claim.", "rule_ids": ["R07", "FAKE99"]},
        {"text": "A fake-only claim.", "rule_ids": ["FAKE01"]},
        {"text": "   ", "rule_ids": ["R01"]},
    ]
    clean, warnings = verify_reading(sentences, IDS)
    assert clean[0]["rule_ids"] == ["R07"]
    assert clean[1]["rule_ids"] == [GENERAL_TAG]
    assert len(clean) == 2
    assert any("FAKE99" in w for w in warnings) and any("FAKE01" in w for w in warnings)


def test_template_reading_only_cites_supplied_rules():
    picked = rules.pick_rules("Will my career be stable?", CHART, ALL_RULES)
    sentences = template_reading(CHART, picked)
    clean, warnings = verify_reading(sentences, IDS)
    assert warnings == []
    cited = {rid for s in clean for rid in s["rule_ids"] if rid != GENERAL_TAG}
    assert cited <= {r["rule_id"] for r in picked}


def test_topic_words_match_whole_words_only():
    assert "personality" not in rules.detect_topics("What is my name?")
    assert "travel" not in rules.detect_topics("Will I remove debt?")
    assert rules.detect_topics("Tell me about myself") == ["personality"]
    assert rules.detect_topics("Will I move abroad?") == ["travel"]


def test_referral_words_match_whole_words_only():
    assert rules.needs_referral("Did my father die?")
    assert not rules.needs_referral("Diet tips?")


def test_rule_count_and_sample_questions_map_to_topics():
    assert len(ALL_RULES) >= 90
    samples = {
        "career": "Will my career be stable?", "relationships": "When will my marriage happen?",
        "home": "How does my home life look?", "travel": "Will I travel abroad?",
        "money": "What does my money outlook look like?", "personality": "What is my nature?",
        "education": "Will I do well in my studies?", "children": "Will I have children?",
        "friends": "Who are my real friends?", "spirituality": "What is my purpose?",
        "change": "Should I switch jobs?", "communication": "How is my speaking style?",
    }
    for topic, question in samples.items():
        assert topic in rules.detect_topics(question), question
