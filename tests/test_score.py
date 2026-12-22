from vndoc.schema import Extraction
from vndoc.score import field_scores, risk_coverage, summary

GT = {
    "a": {
        "seller": "MINIMART ANAN",
        "address": "Chợ Sủi Phú Thị Gia Lâm",
        "date": "2020-08-11",
        "time": "08:06",
        "total": 74000,
    },
    "b": {"seller": None, "address": "212 Đường Trần Phú", "date": "2020-08-14", "time": None, "total": 111000},
}


def test_text_fields_ignore_case_and_accents_but_not_content():
    assert field_scores("seller", "MINIMART ANAN", "Minimart Anan")["exact"] == 1.0
    assert field_scores("seller", "MINIMART ANAN", "MINIMART ANNA")["exact"] == 0.0
    assert 0.8 < field_scores("seller", "MINIMART ANAN", "MINIMART ANNA")["anls"] < 1.0
    assert field_scores("seller", "MINIMART ANAN", "VinCommerce")["anls"] == 0.0
    assert field_scores("seller", "MINIMART ANAN", None)["anls"] == 0.0


def test_fields_missing_from_ground_truth_are_not_scored():
    preds = {r: {**g, "confidence": {}} for r, g in GT.items()}
    s = summary(GT, preds)
    assert s["fields"]["seller"]["n"] == 1 and s["fields"]["time"]["n"] == 1
    assert s["field_accuracy"] == 1.0 and s["receipt_accuracy"] == 1.0


def test_a_null_answer_is_a_miss():
    preds = {"a": {**GT["a"], "total": None}, "b": GT["b"]}
    s = summary(GT, preds)
    assert s["fields"]["total"]["correct"] == 0.5 and s["fields"]["total"]["answered"] == 0.5


def test_routing_keeps_only_confident_fields():
    rows = [{"confidence": c, "correct": ok} for c, ok in [(0.99, True), (0.95, True), (0.9, False), (0.5, True)]]
    best = risk_coverage(rows, 0.98)
    assert best["threshold"] == 0.95 and best["coverage"] == 0.5


def test_extraction_is_normalised_like_the_ground_truth():
    e = Extraction.model_validate(
        {
            "seller": {"value": "MINIMART ANAN", "confidence": 0.9},
            "address": {"value": "ĐC: Chợ Sủi Phú Thị Gia Lâm", "confidence": 0.8},
            "date": {"value": "11/08/2020", "confidence": 0.9},
            "time": {"value": "08:06", "confidence": 0.9},
            "total": {"value": "74,000", "confidence": 0.9},
        }
    ).normalised()
    assert {k: e[k] for k in GT["a"]} == GT["a"]


def test_an_accepted_reading_list_scores_the_closest_one():
    assert field_scores("time", ["18:13", "18:27"], "18:27")["exact"] == 1.0
    assert field_scores("time", ["18:13", "18:27"], "18:20")["exact"] == 0.0
    assert field_scores("seller", ["THE BLUES", "INDOCHINA PLAZA"], "The Blues")["anls"] == 1.0
