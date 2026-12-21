from vndoc.run import from_fields


def test_glm_json_text_is_parsed():
    rec = {
        "text": '```json\n{"seller": "MINIMART ANAN", "address": "", "date": "11/08/2020", "time": "08:06", '
        '"total": "74,000"}\n```'
    }
    p = from_fields(rec)
    assert p["seller"] == "MINIMART ANAN" and p["address"] is None
    assert (p["date"], p["time"], p["total"]) == ("2020-08-11", "08:06", 74000)


def test_baseline_timestamp_box_gives_date_and_time():
    rec = {
        "fields": {"seller": "PHỐ MỎ", "address": "", "timestamp": "Ngày: 13/08/2020 - 20:05", "total": "Tổng: 82,000"},
        "confidence": {"seller": 0.9, "timestamp": 0.8},
    }
    p = from_fields(rec)
    assert (p["date"], p["time"], p["total"]) == ("2020-08-13", "20:05", 82000)
    assert p["confidence"]["date"] == 0.8


def test_unreadable_output_gives_no_fields():
    p = from_fields({"text": "not json"})
    assert all(p[k] is None for k in ("seller", "address", "date", "time", "total"))
