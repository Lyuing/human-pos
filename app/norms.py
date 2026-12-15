"""评分阈值与权重——全部是占位值，不是医院常模。拿到医院口径后只改这个文件。

lin(x, bad, good)：x 取 bad 得 0 分、取 good 得 100 分，中间线性，超出截断（bad 可以大于 good）。
"""

def lin(x, bad, good):
    if x is None:
        return None
    s = (x - bad) / (good - bad)
    return round(max(0.0, min(1.0, s)) * 100, 1)


# 姿态（侧面行走）
TRUNK_DEV = dict(bad=15.0, good=3.0)       # 躯干前后倾偏离竖直的度数
HEAD_ANGLE = dict(bad=45.0, good=70.0)     # 耳-肩连线与水平线夹角，越接近 90 越直立
# 腰肌力量代理（坐到站）
RISE_TIME = dict(bad=3.5, good=1.0)        # 起身时间 s（髋高 10%→90%）
RISE_CV = dict(bad=35.0, good=10.0)        # 多次起身的时间变异 %
# 大腿柔韧代理（行走）
KNEE_ROM = dict(bad=25.0, good=50.0)       # 近侧膝角活动范围 °
LEG_ANGLE_DIFF = dict(bad=6.0, good=1.0)   # 左右腿角度差 °

# 总分 = 各分项按权重加权平均（缺的分项不参与，权重重新归一）
WEIGHTS = {"姿态": 0.4, "腰肌力量（代理）": 0.3, "大腿柔韧（代理）": 0.3}
MIN_COMPONENTS = 2

BANDS = [(90, "优秀"), (75, "良好"), (60, "一般")]  # 其余为"需关注"


def band(score):
    for th, name in BANDS:
        if score >= th:
            return name
    return "需关注"
