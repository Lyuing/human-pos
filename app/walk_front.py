"""正面 / 背面行走：左右腿在冠状面的膝外侧角。

定义（假定口径，待医院确认）：髋-膝-踝三点，在膝的外侧量取的夹角。
180° = 髋膝踝成一直线；>180° 膝向外凸（O 型倾向）；<180° 膝向内扣（X 型倾向）。
"""
import numpy as np

from common import L, angle3, num, plt, require_detected, smooth


def _knee_lateral(H, K, A, lat):
    dev = angle3(H, K, A)                       # 夹角，180 为直；偏离量 = 180 - dev
    dev = 180.0 - dev
    ha, hk = A - H, K - H
    proj = (np.sum(hk * ha, 1) / (np.sum(ha * ha, 1) + 1e-9))[:, None] * ha
    off = hk - proj                               # 膝偏离髋踝连线的向量
    s = np.sign(off[:, 0] * lat)                  # 偏向外侧为正
    s[s == 0] = 1
    return 180.0 + s * dev


def analyse(lms, fps, W, H):
    T = len(lms)
    require_detected(lms)
    P = lambda i: lms[:, int(i), :2]
    V = lambda i: lms[:, int(i), 2]
    pts = [L.LEFT_HIP, L.LEFT_KNEE, L.LEFT_ANKLE, L.RIGHT_HIP, L.RIGHT_KNEE, L.RIGHT_ANKLE, L.LEFT_SHOULDER, L.RIGHT_SHOULDER]
    core = np.min([V(p) for p in pts], axis=0)
    valid = np.isfinite(core) & (core > 0.5)
    if valid.sum() < 15:
        raise ValueError("可用画面太少：请正面或背面拍摄，全身入镜，双腿清晰可见，至少走 3 步")
    hl, hr = P(L.LEFT_HIP), P(L.RIGHT_HIP)
    lat_l = np.sign(np.nanmedian((hl[:, 0] - hr[:, 0])[valid])) or 1.0   # 左腿的外侧在图像 x 的哪一边
    wv = lambda x: np.where(valid, x, np.nan)
    angL = smooth(wv(_knee_lateral(hl, P(L.LEFT_KNEE), P(L.LEFT_ANKLE), lat_l)))
    angR = smooth(wv(_knee_lateral(hr, P(L.RIGHT_KNEE), P(L.RIGHT_ANKLE), -lat_l)))
    mid_sh = (P(L.LEFT_SHOULDER) + P(L.RIGHT_SHOULDER)) / 2
    mid_hp = (hl + hr) / 2
    torso = np.linalg.norm(mid_sh - mid_hp, axis=1)
    spread = float(np.nanmedian((np.abs(P(L.LEFT_SHOULDER)[:, 0] - P(L.RIGHT_SHOULDER)[:, 0]) / (torso + 1e-9))[valid]))

    warnings = []
    if valid.sum() / T < 0.5:
        warnings.append("画面中能稳定识别双腿的帧不足一半，结果仅供参考。")
    if spread < 0.5:
        warnings.append("人物不像是正面或背面行走（肩宽相对躯干偏窄，可能是侧面或斜拍），左右腿角度会失真。")
    if valid.sum() < 45:
        warnings.append("可用帧较少，角度取中位数仍可能不稳；建议多走几步。")

    aL, aR = float(np.nanmedian(angL[valid])), float(np.nanmedian(angR[valid]))
    M = [dict(group="下肢（冠状面）", label="左腿角度", value=num(aL), unit="°", hint="髋-膝-踝在膝外侧的夹角；>180° 膝外凸，<180° 膝内扣"),
         dict(group="下肢（冠状面）", label="右腿角度", value=num(aR), unit="°", hint="同上"),
         dict(group="下肢（冠状面）", label="左右角度差", value=num(abs(aL - aR)), unit="°", hint="越小越对称")]
    values = dict(knee_angle_L=num(aL), knee_angle_R=num(aR), knee_angle_diff=num(abs(aL - aR)))
    meta = dict(fps=num(fps), frames=T, valid_frames=int(valid.sum()), size=[W, H], shoulder_spread=num(spread, 3))
    S = dict(angL=angL, angR=angR, t=np.arange(T) / fps, valid=valid)
    hud = lambda i: [f"左腿 {angL[i]:.1f}°   右腿 {angR[i]:.1f}°"]
    return dict(values=values, metrics=M, warnings=warnings, meta=meta, S=S, valid=valid, hud=hud)


def chart(S, out_png):
    fig, ax = plt.subplots(1, 1, figsize=(8, 3.6))
    t, v = S["t"], S["valid"]
    ax.plot(t[v], S["angL"][v], ".", ms=3, color="#e8830c", label="左腿")
    ax.plot(t[v], S["angR"][v], ".", ms=3, color="#2f6fed", label="右腿")
    ax.axhline(180, color="gray", lw=0.8)
    ax.set_title("膝外侧角（180° 为直线；>180° 外凸，<180° 内扣）"); ax.set_ylabel("°"); ax.set_xlabel("时间 (s)")
    ax.legend(); ax.grid(alpha=0.25)
    plt.tight_layout(); plt.savefig(out_png, dpi=120); plt.close(fig)
