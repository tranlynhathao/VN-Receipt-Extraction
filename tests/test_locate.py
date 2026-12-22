from vndoc.locate import Line, digit_span, locate

LINES = [
    Line("TAP HOA NHA MAY", 300, 100, 700, 140),
    Line("S6 12 Duong S6 7, P. Tan Thuan", 200, 150, 800, 180),
    Line("Quan 7, TP. H6 Chi Minh", 260, 185, 740, 215),
    Line("HOA DON BAN HANG", 300, 300, 700, 330),
    Line("Ngay: 14/11/2026 Gio: 18:42", 100, 360, 640, 390),
    Line("2 x 18.420", 120, 500, 360, 530),
    Line("Tong tien hang:", 100, 800, 400, 830),
    Line("159.500", 600, 800, 760, 830),
    Line("154.500", 600, 880, 760, 910),
    Line("Tien khach dua: 200.000", 100, 920, 760, 950),
]


def test_a_name_is_found_without_its_diacritics():
    assert locate(LINES, "seller", "TẠP HOÁ NHÀ MÂY") == [[300, 100, 700, 140]]


def test_an_address_takes_every_line_it_is_printed_on():
    boxes = locate(LINES, "address", "Số 12 Đường Số 7, P. Tân Thuận, Quận 7, TP. Hồ Chí Minh")
    assert [b[1] for b in boxes] == [150, 185]


def test_the_amount_due_is_the_line_with_exactly_that_number():
    assert locate(LINES, "total", "154.500") == [[600, 880, 760, 910]]


def test_a_date_and_a_time_on_one_line_get_their_own_part_of_it():
    date = locate(LINES, "date", "14/11/2026")[0]
    time = locate(LINES, "time", "18:42")[0]
    assert date[1] == time[1] == 360
    assert date[2] <= time[0]  # the date ends before the time starts


def test_a_time_does_not_match_inside_a_longer_number():
    assert digit_span("2 x 18.420", "1842") is None


def test_a_value_that_is_not_printed_gets_no_box():
    assert locate(LINES, "seller", "Cửa hàng khác hẳn") == []
    assert locate(LINES, "total", None) == []


def test_the_amount_due_wins_over_a_subtotal_with_the_same_number():
    lines = [
        Line("Tong tien hang:", 100, 800, 400, 830),
        Line("181.000", 600, 800, 760, 830),
        Line("TONG THANH TOAN:", 100, 850, 420, 880),
        Line("181.000", 600, 852, 760, 882),
    ]
    assert locate(lines, "total", "181.000") == [[600, 852, 760, 882]]
