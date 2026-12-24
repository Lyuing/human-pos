"""合成关键点序列的逻辑测试（不依赖视频和模型）。运行：cd app && python -m pytest ../tests -q"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import sit_stand, arm_down, walk_front  # noqa: E402
from common import L  # noqa: E402

FPS, W, H = 30.0, 720, 480


def blank(T, near="R"):
    a = np.zeros((T, 33, 3))
    a[:, :, 2] = 0.9
    a[:, [int(x) for x in (L.LEFT_HIP, L.LEFT_KNEE, L.LEFT_ANKLE, L.LEFT_SHOULDER, L.LEFT_EAR, L.LEFT_WRIST)], 2] = 0.6 if near == "R" else 0.95
    return a


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def make_sit_stand(reps=3):
    T = int(FPS * (5 * reps + 3))
    lm = blank(T)
    t = np.arange(T) / FPS
    u = np.zeros(T)
    for r in range(reps):
        t0 = 1.0 + r * 5.0
        u += smoothstep((t - t0) / 1.2) - smoothstep((t - (t0 + 2.2)) / 1.0)
    lean = np.zeros(T)
    for r in range(reps):
        t0 = 1.0 + r * 5.0
        lean += 30 * np.exp(-((t - (t0 + 0.3)) / 0.5) ** 2)
    hipy = 300 - 100 * u
    for side in ("L", "R"):
        hip, sh, kn, an, ear = [int(getattr(L, f"{side == 'L' and 'LEFT' or 'RIGHT'}_{n}")) for n in ("HIP", "SHOULDER", "KNEE", "ANKLE", "EAR")]
        lm[:, hip, 0], lm[:, hip, 1] = 300, hipy
        lm[:, sh, 0] = 300 + 100 * np.sin(np.radians(lean)); lm[:, sh, 1] = hipy - 100 * np.cos(np.radians(lean))
        lm[:, kn, 0], lm[:, kn, 1] = 380, 300
        lm[:, an, 0], lm[:, an, 1] = 380, 400
        lm[:, ear, 0] = lm[:, sh, 0]; lm[:, ear, 1] = lm[:, sh, 1] - 40
    lm[:, int(L.NOSE), 0] = 330; lm[:, int(L.NOSE), 1] = hipy - 130
    # 起身时髋部前移至固定的膝踝上方，站立时膝关节伸直。
    lm[:, [0, 7, 8, 11, 12, 23, 24], 0] += 80 * u[:, None]
    return lm


def test_sit_stand():
    A = sit_stand.analyse(make_sit_stand(3), FPS, W, H)
    v = A["values"]
    assert v["reps"] == 3
    assert 0.6 < v["rise_time"] < 1.2, v          # 平滑阶跃 10%→90% 约 0.7–0.9 s
    assert 0.5 < v["fall_time"] < 1.1, v
    assert 115 < v["trunk_flex"] < 125, v         # 90 + ~30
    assert v["pelvis_delay"] is not None and v["pelvis_delay"] > -0.5


def test_sit_stand_no_motion():
    lm = make_sit_stand(1); lm[:, :, 1] = 250
    try:
        sit_stand.analyse(lm, FPS, W, H); assert False
    except ValueError:
        pass


def test_walk_front_signed():
    T = 90
    lm = blank(T)
    # 左腿在图像右侧(lat=+1)，膝向外 10px → >180；右腿膝向内 10px → <180
    pts = {"LEFT": (400, +10), "RIGHT": (300, +10)}   # (hip x, 膝相对 x 偏移，向图像右为正)
    lm[:, int(L.LEFT_HIP), :2] = (400, 250); lm[:, int(L.LEFT_KNEE), :2] = (410, 300); lm[:, int(L.LEFT_ANKLE), :2] = (400, 350)
    lm[:, int(L.RIGHT_HIP), :2] = (300, 250); lm[:, int(L.RIGHT_KNEE), :2] = (310, 300); lm[:, int(L.RIGHT_ANKLE), :2] = (300, 350)
    lm[:, int(L.LEFT_SHOULDER), :2] = (410, 150); lm[:, int(L.RIGHT_SHOULDER), :2] = (290, 150)
    v = walk_front.analyse(lm, FPS, W, H)["values"]
    assert v["knee_angle_L"] > 185 and v["knee_angle_R"] < 175, v


def test_arm_down():
    T = 150
    lm = blank(T, "R")
    t = np.arange(T) / FPS
    elev = 170 * (1 - smoothstep((t - 1.5) / 1.5))
    for side in ("LEFT", "RIGHT"):
        g = lambda n: int(getattr(L, f"{side}_{n}"))
        lm[:, g("HIP"), :2] = (300, 300); lm[:, g("SHOULDER"), :2] = (300, 200); lm[:, g("EAR"), :2] = (310, 160)
        lm[:, g("KNEE"), :2] = (300, 380); lm[:, g("ANKLE"), :2] = (300, 460)
        lm[:, g("WRIST"), 0] = 300 + 80 * np.sin(np.radians(elev)); lm[:, g("WRIST"), 1] = 200 + 80 * np.cos(np.radians(elev))
    lm[:, int(L.NOSE), :2] = (320, 160)
    A = arm_down.analyse(lm, FPS, W, H)
    assert A["values"]["arm_elev_max"] > 150


def test_single_short_cycle():
    a = sit_stand.analyse(make_sit_stand(1), FPS, W, H)
    assert a["values"]["reps"] == 1
    assert a["values"]["score_ok"]
    assert a["values"]["pelvis_delay"] is not None
    assert a["values"]["fall_time"] > 0


def test_partial_rise_and_missing_leg_are_not_scored():
    lm = make_sit_stand(1)
    lm[:, [11, 12, 23, 24], 1] += .65 * (300 - lm[:, 24, 1, None])
    lm[:, [0, 7, 8, 11, 12, 23, 24], 0] -= lm[:, 24, 0, None].copy() - 300
    result = sit_stand.analyse(lm, FPS, W, H)
    assert result["values"]["rise_time"] is not None
    assert result["values"]["score_ok"] is False
    lm = make_sit_stand(1)
    lm[70:80, [27, 28], 2] = 0
    assert sit_stand.analyse(lm, FPS, W, H)["values"]["score_ok"] is False


def test_missing_end_seat_is_not_scored():
    lm = make_sit_stand(1)[:125]
    assert sit_stand.analyse(lm, FPS, W, H)["values"]["score_ok"] is False
