"""单臂放下（按侧面拍摄处理，视角待医院确认）。

骨盆前倾、胸椎曲度需要骨盆 / 脊柱标记点，MediaPipe 没有，这两项不输出。
这里只给两组"参考量"（不等于报告里的那两项）：躯干前倾、胸背弯曲代理角
（耳-肩-髋夹角相对 180° 的偏离），各取 起始 / 结束 / 最大。
动作区间：手臂抬升角首次达到峰值 80% → 之后首次回落到峰值 20%。
"""
import numpy as np

from common import SIDES, angle3, longest_run, num, pick_near, plt, require_detected, smooth


def analyse(lms, fps, W, H):
    T = len(lms)
    require_detected(lms)
    near, far, vis = pick_near(lms)
    N = SIDES[near]
    P = lambda i: lms[:, int(i), :2]
    V = lambda i: lms[:, int(i), 2]
    trunk_ok = np.isfinite(V(N["sh"])) & (np.min([V(N["sh"]), V(N["hip"]), V(N["ear"])], axis=0) > 0.5)
    if trunk_ok.sum() < 30:
        raise ValueError("可用画面太少：请侧面拍摄、全身入镜、动作完整")

    best = None
    for k in "LR":
        s = SIDES[k]
        ok = np.isfinite(V(s["wrist"])) & (np.minimum(V(s["sh"]), V(s["wrist"])) > 0.4)
        if ok.sum() < 30:
            continue
        v = P(s["wrist"]) - P(s["sh"])
        e = np.degrees(np.arccos(np.clip(v[:, 1] / (np.linalg.norm(v, axis=1) + 1e-9), -1, 1)))  # 0=下垂 180=上举
        e = smooth(np.where(ok, e, np.nan))
        rg = float(np.nanpercentile(e, 95) - np.nanpercentile(e, 5))
        if best is None or rg > best[0]:
            best = (rg, k, e)
    if best is None:
        raise ValueError("看不清手臂：请保证手臂全程在画面内、不被身体遮挡")
    _, arm, elev = best
    emax = float(np.nanpercentile(elev, 95))
    if emax < 60:
        raise ValueError("没有检测到抬臂动作：请拍到手臂上举再放下的完整过程")
    ia = int(np.where(elev >= 0.8 * emax)[0][0])
    later = np.where(elev[ia:] <= 0.2 * emax)[0]
    ib = ia + int(later[0]) if len(later) else T - 1
    if ib - ia < 5:
        raise ValueError("没有检测到手臂放下的过程")

    sh, hp, ear = P(N["sh"]), P(N["hip"]), P(N["ear"])
    dirn = 1 if np.nanmedian((ear[:, 0] - hp[:, 0])[trunk_ok]) >= 0 else -1
    wv = lambda x: np.where(trunk_ok, x, np.nan)
    lean = smooth(wv(np.degrees(np.arctan2((sh[:, 0] - hp[:, 0]) * dirn, hp[:, 1] - sh[:, 1]))))
    kyph = smooth(wv(180.0 - angle3(ear, sh, hp)))

    w = max(3, int(0.3 * fps))
    def trio(x):
        return (float(np.nanmean(x[ia:ia + w])), float(np.nanmean(x[ib - w + 1:ib + 1])), float(np.nanmax(x[ia:ib + 1])))
    ls, le, lm = trio(lean)
    ks, ke, km = trio(kyph)

    warnings = []
    if not len(later):
        warnings.append("视频结束时手臂还没有完全放下，结束值取的是最后一段。")
    if trunk_ok[ia:ib + 1].mean() < 0.6:
        warnings.append("动作期间躯干关键点常被遮挡，参考量不稳。")
    spread = float(np.nanmedian((np.abs(P(SIDES["L"]["sh"])[:, 0] - P(SIDES["R"]["sh"])[:, 0]) /
                                 (np.linalg.norm(sh - hp, axis=1) + 1e-9))[trunk_ok]))
    if spread > 0.5:
        warnings.append("人物看起来是正面或背面，不是侧面；躯干前倾和胸背弯曲的参考量不适用。")
    warnings.append("本视频无法给出骨盆前倾和胸椎曲度（需要骨盆 / 脊柱标记点），这两项留空。")

    values = dict(arm_side=arm, arm_elev_max=num(emax), trunk_lean_start=num(ls), trunk_lean_end=num(le), trunk_lean_max=num(lm),
                  kyph_start=num(ks), kyph_end=num(ke), kyph_max=num(km))
    M = [dict(group="单臂放下（参考量）", label="手臂抬升角峰值", value=num(emax), unit="°", hint=f"{'左' if arm == 'L' else '右'}臂；0° 下垂，180° 上举"),
         dict(group="单臂放下（参考量）", label="躯干前倾 起始 / 结束 / 最大", value=f"{ls:.1f} / {le:.1f} / {lm:.1f}", unit="°", hint="肩髋连线偏离竖直线；正值为前倾"),
         dict(group="单臂放下（参考量）", label="胸背弯曲代理角 起始 / 结束 / 最大", value=f"{ks:.1f} / {ke:.1f} / {km:.1f}", unit="°",
              hint="180°−耳肩髋夹角；越大上背和头颈越前屈。不是临床胸椎曲度")]
    meta = dict(fps=num(fps), frames=T, size=[W, H], near_side=near, segment_s=[num(ia / fps), num(ib / fps)])
    S = dict(elev=elev, lean=lean, kyph=kyph, t=np.arange(T) / fps, ia=ia, ib=ib)
    hud = lambda i: [f"手臂 {elev[i]:.0f}°   躯干前倾 {lean[i]:.1f}°"]
    return dict(values=values, metrics=M, warnings=warnings, meta=meta, S=S, valid=trunk_ok, hud=hud)


def chart(S, out_png):
    t = S["t"]
    fig, ax = plt.subplots(3, 1, figsize=(8, 7), sharex=True)
    for a, k, title, c in [(ax[0], "elev", "手臂抬升角（0° 下垂，180° 上举）", "#e8830c"),
                           (ax[1], "lean", "躯干前倾（正值为前倾）", "#0f7c78"),
                           (ax[2], "kyph", "胸背弯曲代理角（180°−耳肩髋夹角）", "#6a4c93")]:
        a.plot(t, S[k], color=c)
        a.axvspan(t[S["ia"]], t[S["ib"]], color="gray", alpha=0.12)
        a.set_title(title); a.set_ylabel("°"); a.grid(alpha=0.25)
    ax[2].set_xlabel("时间 (s)")
    plt.tight_layout(); plt.savefig(out_png, dpi=120); plt.close(fig)
