import json
import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from bends import analyse
from charts import chart_data


def clip(front, mirror=False, one_side=False):
    t = np.arange((9 if front else 6) * 30) / 30
    degrees = (np.interp(t, [1, 2.3, 2.9, 4, 5, 6, 6.6, 8],
                         [1, -17, -17, 1, 1, 1 if one_side else 22, 1 if one_side else 22, 1])
               if front else np.interp(t, [1, 2.7, 3.3, 5], [4, 62, 62, 5]))
    a = np.radians(degrees)
    x = 400 + (-1 if front else 1) * 150 * np.sin(a)
    y = 320 - 150 * np.cos(a)
    lm = np.zeros((len(t), 33, 3))
    lm[:, :, 2] = .95
    for i, sign in enumerate([1, -1]):
        lm[:, 11+i, 0] = x + sign * (55 if front else 5)
        lm[:, 11+i, 1] = y
        lm[:, 23+i, :2] = [400 + sign * (40 if front else 5), 320]
    lm[:, 0, 0] = x + 30
    if mirror:
        lm[:, :, 0] = 800 - lm[:, :, 0]
    return lm


@pytest.mark.parametrize("front", [True, False])
@pytest.mark.parametrize("mirror", [True, False])
def test_short_angles(front, mirror):
    result = analyse(clip(front, mirror), 30, 800, 600, front=front)
    assert result["values"]["score_ok"] is True
    v = result["values"]
    if front:
        assert [v["left"], v["right"], v["difference"]] == [18, 21, 3]
    else:
        assert [v["forward"], v["flex"], v["return_error"]] == [4, 58, 1]
    json.dumps(chart_data("bend_front" if front else "flex_side", result["S"]), allow_nan=False)
    assert result["hud"](0)


def test_partial_and_occluded():
    lm = clip(True, one_side=True)
    v = analyse(lm, 30, 800, 600, front=True)["values"]
    assert not v["score_ok"]
    assert v["left"] == 18 and v["right"] is None and v["difference"] is None
    lm[66:80, 11] = np.nan
    with pytest.raises(ValueError):
        analyse(lm, 30, 800, 600, front=True)


def test_no_return_and_wrong_view():
    lm = clip(False)
    lm[95:] = lm[95]
    assert analyse(lm, 30, 800, 600, front=False)["values"]["return_error"] is None
    with pytest.raises(ValueError):
        analyse(lm, 30, 800, 600, front=True)


@pytest.mark.parametrize("skip_middle,skip_end", [(True, False), (False, True), (True, True)])
def test_returns_advisory(skip_middle, skip_end):
    lm = clip(True)
    if skip_middle:
        lm[90:180] = np.linspace(lm[89], lm[180], 90)
    if skip_end:
        lm[180:] = lm[180]
    result = analyse(lm, 30, 800, 600, front=True)
    values = result["values"]
    assert values["left"] and values["right"]
    assert values["difference"] == 3
    assert values["score_ok"] is True and result["warnings"]
    message = "".join(result["warnings"])
    assert ("两次侧弯之间" in message) == skip_middle
    assert ("片尾" in message) == skip_end


def test_large_flex_does_not_relax_return_limit():
    lm = clip(False)
    lm[125:] = lm[125]  # 已回程过半，仍明显前倾
    result = analyse(lm, 30, 800, 600, front=False)
    assert result["values"]["flex"] == 58
    assert result["values"]["return_error"] is None
    assert result["values"]["score_ok"] is False


def test_right_first_continuous():
    lm = clip(True)
    lm[90:180] = np.linspace(lm[89], lm[180], 90)
    lm[:, [11, 12], 0] = 800 - lm[:, [12, 11], 0]
    lm[180:] = lm[180]
    values = analyse(lm, 30, 800, 600, front=True)["values"]
    assert values["score_ok"]
    assert (values["left"], values["right"], values["difference"]) == (21, 18, 3)
