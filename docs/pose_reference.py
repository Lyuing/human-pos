"""二维几何与事件参考实现。输入已质控、校平，时间单位为秒。"""
from math import atan2, degrees, hypot, isclose


def lean(shoulder, hip, direction):
    dx, dy = shoulder[0] - hip[0], hip[1] - shoulder[1]
    if direction not in (-1, 1) or hypot(dx, dy) == 0:
        raise ValueError("检查方向或重合点")
    return degrees(atan2(direction * dx, dy))


def level(left, right):
    width = abs(right[0] - left[0])
    if not width:
        raise ValueError("横向跨度不足")
    return degrees(atan2(left[1] - right[1], width))


def crossing(x, threshold, fps=30, sign=1, hold=0.1):
    # 连续有效区间内首次持续越线。切片调用需加回时间原点。
    n = max(1, round(fps * hold))
    y = [sign * (a - threshold) for a in x]
    for i in range(1, len(y) - n + 1):
        if y[i-1] < 0 and all(a >= 0 for a in y[i:i+n]):
            return (i - 1 - y[i-1] / (y[i] - y[i-1])) / fps
    return None


if __name__ == "__main__":
    assert lean((0, 0), (0, 100), 1) == 0
    assert lean((100, 0), (0, 100), 1) == lean((-100, 0), (0, 100), -1) == 45
    assert isclose(level((100, 100), (0, 90)), 5.710593, abs_tol=1e-6)
    assert crossing([0, 1, 0, 0], .5) is None
    assert crossing([0, 1, float("nan"), 1], .5) is None
    u = [i / 60 for i in range(61)] + [1] * 10
    assert isclose(crossing(u, .9) - crossing(u, .1), 1.6)
    assert isclose(crossing(u[::-1], .1, sign=-1) - crossing(u[::-1], .9, sign=-1), 1.6)
    assert isclose(crossing([0, 1, 1, 1], .5), 1 / 60)
    print("8 checks passed")
