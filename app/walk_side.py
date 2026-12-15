"""侧面行走：躯干、头颈、骨盆起伏、膝角、步点。"""
import numpy as np
from scipy.signal import find_peaks

from common import (L, SIDES, angle3, longest_run, num, pick_near, plt, require_detected, smooth)


def analyse(lms, fps, W, H):
    T = len(lms)
    require_detected(lms)
    P = lambda i: lms[:, int(i), :2]
    V = lambda i: lms[:, int(i), 2]
    near, far, vis = pick_near(lms)
    N, F = SIDES[near], SIDES[far]

    core = np.min([V(N["hip"]), V(N["knee"]), V(N["ankle"]), V(N["sh"])], axis=0)
    hipx_raw = (P(L.LEFT_HIP)[:, 0] + P(L.RIGHT_HIP)[:, 0]) / 2
    valid = np.isfinite(core) & (core > 0.5) & (hipx_raw > 0.05 * W) & (hipx_raw < 0.95 * W)
    if valid.sum() < 15:
        raise ValueError("可用画面太少：请保证全身入镜、侧面拍摄、至少走 3 步")
    s, e = longest_run(valid)

    hx = smooth(np.where(valid, hipx_raw, np.nan), 9)
    direction = 1 if np.nanmedian(np.diff(hx[s:e])) >= 0 else -1
    spd = np.abs(np.gradient(hx))
    ref = np.percentile(spd[s:e], 75)
    mask = spd > 0.4 * ref
    w0, w1 = s, e
    for i in range(s, e - 5):
        if mask[i:i + 5].all():
            w0 = i
            break
    for i in range(e - 1, s + 5, -1):
        if mask[i - 4:i + 1].all():
            w1 = i + 1
            break
    if w1 - w0 < 15:
        w0, w1 = s, e
    sl = slice(w0, w1)

    wv = lambda x: np.where(valid, x, np.nan)
    kneeN = smooth(wv(angle3(P(N["hip"]), P(N["knee"]), P(N["ankle"]))))
    kneeF = smooth(wv(angle3(P(F["hip"]), P(F["knee"]), P(F["ankle"]))))
    shN, hpN, earN = P(N["sh"]), P(N["hip"]), P(N["ear"])
    torso = np.linalg.norm(shN - hpN, axis=1)
    trunk = smooth(wv(np.degrees(np.arctan2((shN[:, 0] - hpN[:, 0]) * direction, hpN[:, 1] - shN[:, 1]))))
    head_ang = smooth(wv(np.degrees(np.arctan2(shN[:, 1] - earN[:, 1], (earN[:, 0] - shN[:, 0]) * direction))))
    head_off = smooth(wv((earN[:, 0] - shN[:, 0]) * direction / (torso + 1e-9)))
    hip_y = smooth(wv(hpN[:, 1] / (torso + 1e-9)))
    ank_sep = smooth(wv((P(L.LEFT_ANKLE)[:, 0] - P(L.RIGHT_ANKLE)[:, 0]) * direction), 15)

    d = ank_sep[sl]
    rng = float(np.nanmax(d) - np.nanmin(d))
    kw = dict(distance=max(1, int(0.4 * fps)), prominence=max(1e-6, 0.3 * rng))
    pk_p, _ = find_peaks(d, **kw)
    pk_n, _ = find_peaks(-d, **kw)
    steps = np.sort(np.concatenate([pk_p, pk_n])).astype(int)
    t = np.arange(T) / fps
    step_t = t[sl][steps] if len(steps) else np.array([])
    iv = np.diff(step_t)
    cadence = 60 / np.mean(iv) if len(iv) >= 2 else None
    cv = float(np.std(iv) / np.mean(iv) * 100) if len(iv) >= 2 else None
    torso_med = float(np.nanmedian(torso[sl]))
    dur = (w1 - w0) / fps
    speed = abs(hx[w1 - 1] - hx[w0]) / torso_med / dur if dur > 0 and torso_med > 0 else None

    def stat(x):
        x = x[sl]
        return dict(mean=np.nanmean(x), mn=np.nanmin(x), mx=np.nanmax(x), rom=np.nanmax(x) - np.nanmin(x))

    kN, kF = stat(kneeN), stat(kneeF)
    tr, ha, ho, hy = stat(trunk), stat(head_ang), stat(head_off), stat(hip_y)
    far_ok = min(vis["L"], vis["R"]) > 0.75
    sym = abs(kN["rom"] - kF["rom"]) / ((kN["rom"] + kF["rom"]) / 2 + 1e-9) * 100 if far_ok else None
    spread = float(np.nanmedian(np.maximum(
        np.abs(P(L.LEFT_SHOULDER)[:, 0] - P(L.RIGHT_SHOULDER)[:, 0]),
        np.abs(P(L.LEFT_HIP)[:, 0] - P(L.RIGHT_HIP)[:, 0]))[sl] / (torso[sl] + 1e-9)))

    warnings = []
    if valid.sum() / T < 0.5:
        warnings.append("画面中能稳定识别人体的帧不足一半，结果仅供参考。建议全身入镜、背景简洁。")
    if len(steps) < 4:
        warnings.append(f"只检测到 {len(steps)} 个步点，步频和节奏数据不稳定。建议至少连续走 6 步以上。")
    if not far_ok:
        warnings.append("侧面拍摄时远侧腿被身体遮挡，关键点位置不可靠，所以不输出左右对称性；步点为估算值。")
    if spread > 0.35:
        warnings.append("人物不像是正侧面行走（肩/髋左右展开较大），膝角和躯干角度会有透视误差，建议垂直于行走方向拍摄。")
    if w1 - w0 < 0.25 * T:
        warnings.append("有效行走片段较短，请让人物从画面一侧完整走到另一侧。")

    nm, fm_ = ("左", "右") if near == "L" else ("右", "左")
    M = []
    def add(g, label, v, unit, hint, nd=1): M.append(dict(group=g, label=label, value=num(v, nd), unit=unit, hint=hint))
    add("步态节律", "检测到的步点数", len(steps), "步", "由双踝水平间距的峰谷判定", 0)
    add("步态节律", "步频", cadence, "步/分", "成人常见约 100–120；儿童通常更高")
    add("步态节律", "步间隔变异系数", cv, "%", "越小说明节奏越均匀")
    add("步态节律", "行走速度", speed, "躯干长/秒", "用躯干长度做单位，免去标定相机距离", 2)
    add("下肢", f"{nm}腿（近侧）膝角均值", kN["mean"], "°", "髋-膝-踝夹角，180° 为伸直")
    add("下肢", f"{nm}腿膝角活动范围", kN["rom"], "°", "步行周期内最大与最小膝角之差")
    add("下肢", f"{nm}腿最大屈曲（最小膝角）", kN["mn"], "°", "摆动期屈膝最深处")
    add("下肢", f"{fm_}腿（远侧）膝角活动范围", kF["rom"] if far_ok else None, "°", "远侧被遮挡时不输出")
    add("下肢", "左右膝活动范围差异", sym, "%", "远侧被遮挡时不输出；越大越不对称")
    add("躯干与头颈", "躯干前倾均值", tr["mean"], "°", "肩髋连线偏离竖直线；正值为朝行进方向前倾")
    add("躯干与头颈", "躯干前倾变化范围", tr["rom"], "°", "行走中躯干摆动幅度")
    add("躯干与头颈", "头颈角均值", ha["mean"], "°", "耳-肩连线与水平线夹角；90° 为耳在肩正上方，不是临床颅颈角（CVA）")
    add("躯干与头颈", "头部前伸偏移", ho["mean"] * 100, "%躯干长", "耳相对肩的水平前移量；正值为前伸")
    add("躯干与头颈", "骨盆垂直起伏", hy["rom"] * 100, "%躯干长", "髋部上下起伏幅度")

    values = dict(
        trunk_mean_angle=num(90 + tr["mean"]),     # 报告"躯干平均"：90° 为直立，>90° 为前倾（按样例数值反推的约定）
        head_angle=num(ha["mean"]),                # 报告"头部前伸"：耳-肩线与水平线夹角
        neck_shoulder=num(ho["mean"], 3),          # 报告"颈肩距离"：耳相对肩的水平偏移 / 躯干长
        pelvis_amp=num(hy["rom"] * 100),           # 报告"骨盆幅度"：髋垂直起伏 / 躯干长 × 100
        knee_rom_near=num(kN["rom"]), knee_rom_far=num(kF["rom"]) if far_ok else None,
        cadence=num(cadence), steps=int(len(steps)))
    meta = dict(fps=num(fps), frames=T, valid_frames=int(valid.sum()), size=[W, H], near_side=near,
                far_side_visible=bool(far_ok), direction="左→右" if direction == 1 else "右→左",
                walking_window_s=[num(t[w0]), num(t[w1 - 1])], side_view_spread=num(spread, 3))
    S = dict(kneeN=kneeN, kneeF=kneeF, trunk=trunk, ank_sep=ank_sep, steps=steps + w0, w0=w0, w1=w1,
             far_ok=far_ok, nm=nm, fm=fm_, t=t)
    hud = lambda i: [f"{nm}膝角 {kneeN[i]:.0f}°   躯干前倾 {trunk[i]:.1f}°", f"头颈角 {head_ang[i]:.0f}°"]
    return dict(values=values, metrics=M, warnings=warnings, meta=meta, S=S, valid=valid, hud=hud)


def chart(S, out_png):
    t, w0, w1 = S["t"], S["w0"], S["w1"]
    sl = slice(w0, w1)
    fig, ax = plt.subplots(3, 1, figsize=(8, 8.5), sharex=True)
    ax[0].plot(t[sl], S["kneeN"][sl], color="#e8830c", label=f"{S['nm']}腿（近侧）")
    if S["far_ok"]:
        ax[0].plot(t[sl], S["kneeF"][sl], color="#2f6fed", label=f"{S['fm']}腿（远侧）")
    ax[0].set_title("膝角（180° 为伸直）"); ax[0].set_ylabel("°"); ax[0].legend(loc="lower left")
    ax[1].plot(t[sl], S["trunk"][sl], color="#0f7c78"); ax[1].axhline(0, color="gray", lw=0.8)
    ax[1].set_title("躯干前倾（正值为朝行进方向前倾）"); ax[1].set_ylabel("°")
    st = S["steps"]
    ax[2].plot(t[sl], S["ank_sep"][sl], color="#6a4c93")
    ax[2].plot(t[st], S["ank_sep"][st], "ro")
    ax[2].set_title("双踝水平间距与步点"); ax[2].set_ylabel("像素"); ax[2].set_xlabel("时间 (s)")
    for a in ax:
        a.grid(alpha=0.25)
    plt.tight_layout(); plt.savefig(out_png, dpi=120); plt.close(fig)
