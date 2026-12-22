import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("open_ocr", Path(__file__).parents[1] / "jobs" / "open_ocr.py")
open_ocr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(open_ocr)


def test_loop_detected():
    assert open_ocr.looping(list(range(20)) + list(range(9)) * 4)
    assert open_ocr.looping([5] * 40)


def test_no_loop_in_normal_text():
    assert not open_ocr.looping(list(range(300)))
    assert not open_ocr.looping(list(range(9)) * 3)  # three repeats is allowed (identical item lines)
