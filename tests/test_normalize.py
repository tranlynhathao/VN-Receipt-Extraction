import pytest

from vndoc import normalize as N


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Tổng tiền: 74,000", 74000),
        ("TỔNG TIỀN PHẢI T.TOÁN 36.000", 36000),
        ("Tổng số thanh toán 111.000đ", 111000),
        ("Tiền Thanh Toán 35 000", 35000),
        ("Tong so tien thanh toan: 36,490.00", 36490),
        ("TOTAL 55, 000", 55000),
        ("TONG CONG 92. 400d", 92400),
        ("T. CỘNG 168,000 168,000", 168000),
        ("Tổng cộng 1,095,000", 1095000),
        ("Thanh Toán 35000", 35000),
        ("Tổng tiền:", None),
        (125000, 125000),
    ],
)
def test_amount(text, expected):
    assert N.amount(text) == expected


@pytest.mark.parametrize(
    "text, day, clock",
    [
        ("Ngày bán: 12/08/2020 17:57", "2020-08-12", "17:57"),
        ("Thời gian: 18:55:02 - 09/08/2020", "2020-08-09", "18:55"),
        ("Thời gian: 10:05:55 - 15/08/2020", "2020-08-15", "10:05"),
        ("Ngày: 13/08/2020-17:33", "2020-08-13", "17:33"),
        ("Ngày giờ vào: 30.09.2020 20:45", "2020-09-30", "20:45"),
        ("Thời gian: 02.10.2020 14.43", "2020-10-02", "14:43"),
        ("15/08/2020 02:41:09 PM", "2020-08-15", "14:41"),
        ("Ngày: 11-08-2020", "2020-08-11", None),
        ("Thời gian 16 26 50", None, "16:26"),
        ("2020-08-12 09:30", "2020-08-12", "09:30"),
        ("", None, None),
    ],
)
def test_date_and_time(text, day, clock):
    assert N.date(text) == day
    assert N.time(text) == clock


def test_captions_are_removed():
    assert N.address("ĐC: 212 Đường Trần Phú-Cẩm Phả") == "212 Đường Trần Phú-Cẩm Phả"
    assert N.address("Địa chỉ: 134 Lê Lợi") == "134 Lê Lợi"
    assert N.seller("Tên đại lý: VINMART") == "VINMART"
    assert N.seller("TÊN ĐẠI LÝ VGH_VINMART_4939_VMQNH") == "VGH_VINMART_4939_VMQNH"
    assert N.seller("TIỀN ĐẠI LÝ: 5156 VINMART") == "5156 VINMART"
    assert N.seller("Cửa hang: INDOCHINA PLAZA") == "INDOCHINA PLAZA"
    assert N.seller("KAI TEA KAI TEA") == "KAI TEA"
    assert N.seller("PHÚC LONG PHÚC LONG") == "PHÚC LONG"
    assert N.seller("CỬA HÀNG NĂM OÁNH") == "CỬA HÀNG NĂM OÁNH"


def test_fold_ignores_case_accents_and_punctuation():
    assert N.fold("PHỐ MỎ") == N.fold("phô mỏ,") == "pho mo"
    assert N.fold("Đường") == "duong"


def test_grouped_amount_wins_over_counter_and_phone_numbers():
    assert N.amount("TẠI QUẦY 01 01 200.000 Đ") == 200000
    assert N.amount("Tổng cộng: 7.000 ĐT 0333863328") == 7000
    assert N.amount("TỔNG: 13. 843. 000 Đ") == 13843000


def test_written_out_date():
    assert N.date("Ngày 14 tháng 08 năm 2020") == "2020-08-14"
    assert N.date("Thời gian: 10:40:09-13/08/2020") == "2020-08-13"
    assert N.date("11 / 08 / 2020 - 22 04") == "2020-08-11"
