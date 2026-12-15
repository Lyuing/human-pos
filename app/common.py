"""公共部分：视频预处理、关键点提取、骨骼线渲染。角度一律在像素坐标系下计算。"""
import glob
import math
import os
import subprocess

import cv2
import numpy as np
import mediapipe as mp
from scipy.signal import savgol_filter
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from PIL import Image, ImageDraw, ImageFont

MAX_SIDE = int(os.getenv("MAX_SIDE", "960"))
L = mp.solutions.pose.PoseLandmark


def _find_font():
    for p in ["/usr/share/fonts/**/*CJK*Regular*.ttc", "/usr/share/fonts/**/*CJK*.ttc",
              "/usr/share/fonts/**/*CJK*.otf", "/usr/share/fonts/**/*Han*Sans*.*"]:
        for f in glob.glob(p, recursive=True):
            return f
    return None


FONT_PATH = _find_font()
if FONT_PATH:
    fm.fontManager.addfont(FONT_PATH)
    plt.rcParams["font.sans-serif"] = [fm.FontProperties(fname=FONT_PATH).get_name()]
plt.rcParams["axes.unicode_minus"] = False

SIDES = {
    "L": dict(hip=L.LEFT_HIP, knee=L.LEFT_KNEE, ankle=L.LEFT_ANKLE, sh=L.LEFT_SHOULDER, ear=L.LEFT_EAR,
              elbow=L.LEFT_ELBOW, wrist=L.LEFT_WRIST),
    "R": dict(hip=L.RIGHT_HIP, knee=L.RIGHT_KNEE, ankle=L.RIGHT_ANKLE, sh=L.RIGHT_SHOULDER, ear=L.RIGHT_EAR,
              elbow=L.RIGHT_ELBOW, wrist=L.RIGHT_WRIST),
}


# ---------------------------------------------------------------- helpers
def angle3(a, b, c):
    """a-b-c 在 b 处的夹角（度），输入 (T,2)。"""
    v1, v2 = a - b, c - b
    cos = (v1 * v2).sum(1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def smooth(x, w=9):
    x = np.asarray(x, float).copy()
    bad = ~np.isfinite(x)
    if bad.all() or len(x) < w + 2:
        return x
    idx = np.arange(len(x))
    x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return savgol_filter(x, w, 2)


def num(v, nd=2):
    if v is None:
        return None
    v = float(v)
    return round(v, nd) if math.isfinite(v) else None


def require_detected(lms):
    if np.isnan(lms[:, :, 2]).all():
        raise ValueError("没有检测到人体，请确认人物全身入镜")


def pick_near(lms):
    """侧面拍摄时，按下肢关键点的可见度判断哪一侧离镜头近。"""
    vis = {}
    for k, s in SIDES.items():
        m = np.min([lms[:, int(s[x]), 2] for x in ("hip", "knee", "ankle")], axis=0)
        vis[k] = float(np.nanmedian(m)) if np.isfinite(m).any() else 0.0
    near = "L" if vis["L"] >= vis["R"] else "R"
    return near, ("R" if near == "L" else "L"), vis


def longest_run(valid):
    best, st = (0, 0), None
    n = len(valid)
    for i, v in enumerate(valid):
        if v and st is None:
            st = i
        if st is not None and (not v or i == n - 1):
            e = i if not v else i + 1
            if e - st > best[1] - best[0]:
                best = (st, e)
            st = None
    return best


def crossings(u, thr, up=True):
    """序列 u 穿过阈值 thr 的位置（小数帧号）。"""
    a, b = u[:-1], u[1:]
    m = ((a < thr) & (b >= thr)) if up else ((a >= thr) & (b < thr))
    i = np.where(m)[0]
    return i + (thr - a[i]) / (b[i] - a[i] + 1e-9)


# ---------------------------------------------------------------- video in
def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip().splitlines()[0])
    except Exception:
        raise ValueError("无法读取这个视频文件")


def normalize(src, dst):
    """统一成 H.264、固定 30fps、长边不超过 MAX_SIDE，并按手机的旋转标记转正。
    手机视频常是 HEVC 或可变帧率，不先统一会让时间类指标失真。"""
    vf = (f"fps=30,scale='if(gt(iw,ih),min({MAX_SIDE},iw),-2)':'if(gt(iw,ih),-2,min({MAX_SIDE},ih))'")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-an", "-vf", vf, "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", dst],
                       capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise ValueError("视频无法解码，请换 mp4 / mov（H.264）格式重试")


def extract(video_path, progress):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError("无法打开视频文件，请换一个 mp4/mov 文件")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    lms, W, H = [], 0, 0
    with mp.solutions.pose.Pose(model_complexity=1, smooth_landmarks=True,
                                min_detection_confidence=0.5, min_tracking_confidence=0.5) as pose:
        i = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if not W:
                H, W = f.shape[:2]
            r = pose.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            if r.pose_landmarks:
                a = np.array([[p.x * W, p.y * H, p.visibility] for p in r.pose_landmarks.landmark])
            else:
                a = np.full((33, 3), np.nan)
            lms.append(a)
            i += 1
            if total and i % 5 == 0:
                progress(min(1.0, i / total), "正在识别人体关键点")
    cap.release()
    if not lms:
        raise ValueError("视频中没有读到画面")
    return np.array(lms), fps, W, H


# ---------------------------------------------------------------- video out
CONN = [(L.LEFT_SHOULDER, L.RIGHT_SHOULDER), (L.LEFT_SHOULDER, L.LEFT_ELBOW), (L.LEFT_ELBOW, L.LEFT_WRIST),
        (L.RIGHT_SHOULDER, L.RIGHT_ELBOW), (L.RIGHT_ELBOW, L.RIGHT_WRIST),
        (L.LEFT_SHOULDER, L.LEFT_HIP), (L.RIGHT_SHOULDER, L.RIGHT_HIP), (L.LEFT_HIP, L.RIGHT_HIP),
        (L.LEFT_HIP, L.LEFT_KNEE), (L.LEFT_KNEE, L.LEFT_ANKLE), (L.LEFT_ANKLE, L.LEFT_HEEL), (L.LEFT_HEEL, L.LEFT_FOOT_INDEX),
        (L.RIGHT_HIP, L.RIGHT_KNEE), (L.RIGHT_KNEE, L.RIGHT_ANKLE), (L.RIGHT_ANKLE, L.RIGHT_HEEL), (L.RIGHT_HEEL, L.RIGHT_FOOT_INDEX)]
C_LEFT, C_RIGHT, C_MID = (40, 160, 255), (255, 120, 60), (80, 220, 80)  # BGR


def _hud(frame, lines, font):
    h = 12 + 28 * len(lines)
    x0, y0, x1 = 8, 8, min(frame.shape[1] - 8, 360)
    crop = (frame[y0:y0 + h, x0:x1] * 0.3).astype(np.uint8)
    img = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(img)
    for k, ln in enumerate(lines):
        dr.text((8, 6 + 28 * k), ln, font=font, fill=(255, 255, 255))
    frame[y0:y0 + h, x0:x1] = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def render(video_path, lms, valid, hud, fps, out_mp4, progress):
    cap = cv2.VideoCapture(video_path)
    tmp = out_mp4 + ".tmp.mp4"
    ok, f = cap.read()
    if not ok:
        raise ValueError("视频无法解码")
    H, W = f.shape[:2]
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    font = ImageFont.truetype(FONT_PATH, 20) if FONT_PATH else ImageFont.load_default()
    T = len(lms)
    for i in range(T):
        ok, f = cap.read()
        if not ok:
            break
        if valid[i]:
            for a, b in CONN:
                if lms[i, a, 2] > 0.4 and lms[i, b, 2] > 0.4:
                    left = a.name.startswith("LEFT") or b.name.startswith("LEFT")
                    right = a.name.startswith("RIGHT") or b.name.startswith("RIGHT")
                    col = C_LEFT if left and not right else C_RIGHT if right and not left else C_MID
                    cv2.line(f, tuple(lms[i, a, :2].astype(int)), tuple(lms[i, b, :2].astype(int)), col, 3, cv2.LINE_AA)
            for j in L:
                if j.value in (0, 7, 8, 11, 12, 23, 24, 25, 26, 27, 28) and lms[i, j, 2] > 0.4:
                    cv2.circle(f, tuple(lms[i, j, :2].astype(int)), 5, (255, 255, 255), -1, cv2.LINE_AA)
            lines = hud(i)
            if lines:
                _hud(f, lines, font)
        vw.write(f)
        if i % 5 == 0:
            progress(i / T, "正在绘制骨骼线视频")
    vw.release()
    cap.release()
    progress(1.0, "正在编码视频")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c:v", "libx264", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4], check=True)
    os.remove(tmp)
