import calendar
from datetime import datetime, timezone
import glob
import json
import os
import secrets
import shutil
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from common import probe_duration
from pipeline import run_slot
from report import build_report, detail_metrics, restore_bend_score
from guide import indicator_guide
from slots import COMMON_TIPS, SLOTS

DATA_DIR = os.getenv("DATA_DIR", "/data")
CASES_DIR = os.path.join(DATA_DIR, "cases")
MAX_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))
MAX_SECONDS = float(os.getenv("MAX_VIDEO_SECONDS", "30"))
RESULT_MONTHS = int(os.getenv("RETENTION_MONTHS", "3"))
if RESULT_MONTHS < 1:
    raise ValueError("RETENTION_MONTHS 必须为正整数")
UPLOAD_HOURS = float(os.getenv("RETENTION_HOURS", "24"))
WORKERS = int(os.getenv("WORKERS", "1"))
ALLOWED = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}

os.makedirs(CASES_DIR, exist_ok=True)
pool = ThreadPoolExecutor(max_workers=WORKERS)
lock = threading.RLock()
cases = {}   # cid -> {"slots": {slot: {status, progress, message}}}
app = FastAPI(title="多模态脊柱平衡评估 MVP")


def cdir(cid): return os.path.join(CASES_DIR, cid)
def sdir(cid, slot): return os.path.join(cdir(cid), "slots", slot)
def find_raw(cid, slot):
    g = glob.glob(os.path.join(cdir(cid), "raw", slot + ".*"))
    return g[0] if g else None


def save_case(cid, state=None):
    c = cases[cid] if state is None else state
    tmp = os.path.join(cdir(cid), "case.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(cdir(cid), "case.json"))


def get_case(cid):
    if not cid.isalnum() or len(cid) > 32:
        raise HTTPException(404, "任务不存在")
    with lock:
        if cid in cases:
            return cases[cid]
        p = os.path.join(cdir(cid), "case.json")
        if not os.path.exists(p):
            raise HTTPException(404, "任务不存在或已过期，请重新开始")
        data = json.load(open(p, encoding="utf-8"))
        slots = {s: data.get("slots", {}).get(s) or dict(status="empty", progress=0, message="") for s in SLOTS}
        for s, st in slots.items():   # 服务重启时中断的任务
            if st["status"] in ("queued", "running"):
                if find_raw(cid, s):
                    st.update(status="uploaded", progress=0, message="服务重启过，请重新点击分析")
                else:
                    st.update(status="error", progress=0, message="服务重启过，请重新上传这个视频")
        cases[cid] = dict(slots=slots)
        return cases[cid]


def set_slot(cid, slot, **kw):
    with lock:
        cases[cid]["slots"][slot].update(kw)
        save_case(cid)


def result_expiry(timestamp):
    completed = datetime.fromtimestamp(timestamp, timezone.utc)
    year, month = divmod(completed.month - 1 + RESULT_MONTHS, 12)
    year += completed.year
    month += 1
    day = min(completed.day, calendar.monthrange(year, month)[1])
    return completed.replace(year=year, month=month, day=day).timestamp()


def purge():
    now = time.time()
    cutoff = now - UPLOAD_HOURS * 3600
    for d in glob.glob(os.path.join(CASES_DIR, "*")):
        cid = os.path.basename(d)
        try:
            with lock:
                cached = cases.get(cid)
                if cached and any(st["status"] in ("queued", "running")
                                  for st in cached["slots"].values()):
                    continue
                # Each action expires independently. A later upload must not
                # extend older results or keep unprocessed videos for months.
                keep = os.path.getmtime(d) > cutoff
                expired = set()
                for path in glob.glob(os.path.join(d, "slots", "*", "result.json")):
                    if now < result_expiry(os.path.getmtime(path)):
                        keep = True
                    else:
                        folder = os.path.dirname(path)
                        shutil.rmtree(folder)
                        expired.add(os.path.basename(folder))
                for path in glob.glob(os.path.join(d, "raw", "*")):
                    if os.path.getmtime(path) > cutoff:
                        keep = True
                    else:
                        os.remove(path)
                        expired.add(os.path.splitext(os.path.basename(path))[0])
                if not keep:
                    shutil.rmtree(d)
                    cases.pop(cid, None)
                elif expired:
                    state = cached
                    if state is None:
                        with open(os.path.join(d, "case.json"), encoding="utf-8") as f:
                            state = json.load(f)
                    for slot in expired:
                        state["slots"][slot] = dict(status="empty", progress=0, message="")
                    save_case(cid, state)
        except (OSError, json.JSONDecodeError):
            traceback.print_exc()


def _purge_loop():
    while True:
        time.sleep(1800)
        purge()


threading.Thread(target=_purge_loop, daemon=True).start()


# ------------------------------------------------------------------ API
@app.get("/api/slots")
def slots_info():
    return dict(slots=[dict(slot=k, **v) for k, v in SLOTS.items()], common_tips=COMMON_TIPS,
                limits=dict(max_mb=MAX_MB, max_seconds=MAX_SECONDS), guide=indicator_guide())


@app.post("/api/cases")
def create_case():
    purge()
    cid = secrets.token_hex(8)
    os.makedirs(cdir(cid), exist_ok=True)
    with lock:
        cases[cid] = dict(slots={s: dict(status="empty", progress=0, message="") for s in SLOTS})
        save_case(cid)
    return dict(case_id=cid)


@app.put("/api/cases/{cid}/videos/{slot}")
async def upload(cid: str, slot: str, file: UploadFile):
    c = get_case(cid)
    if slot not in SLOTS:
        raise HTTPException(404, "未知的视频类型")
    if c["slots"][slot]["status"] in ("queued", "running"):
        raise HTTPException(409, "这个视频正在分析，请等它完成后再替换")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"不支持的格式 {ext or '(无扩展名)'}，请上传 mp4 / mov")
    raw_dir = os.path.join(cdir(cid), "raw")
    os.makedirs(raw_dir, exist_ok=True)
    for old in glob.glob(os.path.join(raw_dir, slot + ".*")):
        os.remove(old)
    dst = os.path.join(raw_dir, slot + ext)
    size = 0
    with open(dst, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_MB << 20:
                f.close(); os.remove(dst)
                raise HTTPException(413, f"文件超过 {MAX_MB} MB")
            f.write(chunk)
    try:
        dur = await run_in_threadpool(probe_duration, dst)
    except ValueError as e:
        os.remove(dst)
        raise HTTPException(400, str(e))
    if dur > MAX_SECONDS:
        os.remove(dst)
        raise HTTPException(400, f"视频 {dur:.0f} 秒，超过 {MAX_SECONDS:.0f} 秒上限，请剪短后再传")
    shutil.rmtree(sdir(cid, slot), ignore_errors=True)   # 替换视频后，旧结果作废
    set_slot(cid, slot, status="uploaded", progress=0, message="")
    return dict(ok=True, duration=round(dur, 1))


def _job(cid, slot):
    raw = find_raw(cid, slot)
    out = sdir(cid, slot)
    def progress(p, m):
        set_slot(cid, slot, status="running", progress=round(float(p), 3), message=m)
    try:
        if not raw:
            raise ValueError("找不到已上传的视频，请重新上传")
        progress(0, "开始分析")
        run_slot(slot, raw, out, progress)
        set_slot(cid, slot, status="done", progress=1.0, message="")
    except ValueError as e:
        shutil.rmtree(out, ignore_errors=True)
        set_slot(cid, slot, status="error", progress=0, message=str(e))
    except Exception:
        traceback.print_exc()
        shutil.rmtree(out, ignore_errors=True)
        set_slot(cid, slot, status="error", progress=0, message="分析时出错了，请换一段视频再试")
    finally:
        if raw and os.path.exists(raw):
            os.remove(raw)   # 原始视频分析完即删


@app.post("/api/cases/{cid}/analyze")
def analyze(cid: str):
    c = get_case(cid)
    todo = [s for s in SLOTS if c["slots"][s]["status"] == "uploaded"]
    if not todo:
        raise HTTPException(400, "没有待分析的视频，请先选择视频")
    for s in todo:
        set_slot(cid, s, status="queued", progress=0, message="排队中")
        pool.submit(_job, cid, s)
    return dict(ok=True, queued=todo)


@app.get("/api/cases/{cid}")
def case_state(cid: str):
    c = get_case(cid)
    with lock:
        slot_state = json.loads(json.dumps(c["slots"]))
    results, detail = {}, {}
    for s, st in slot_state.items():
        p = os.path.join(sdir(cid, s), "result.json")
        if st["status"] == "done" and os.path.exists(p):
            r = json.load(open(p, encoding="utf-8"))
            if s == "bend_front":
                r = restore_bend_score(r)
            results[s] = r
            detail[s] = dict(interactive=r.get("interactive", False), metrics=detail_metrics(r["metrics"]),
                             warnings=r["warnings"], meta=r["meta"])
        elif st["status"] == "done":
            st.update(status="error", message="结果文件丢失，请重新上传")
    return dict(case_id=cid, slots=slot_state, detail=detail, report=build_report(results, slot_state))


@app.get("/api/cases/{cid}/slots/{slot}/{kind}")
def slot_file(cid: str, slot: str, kind: str):
    get_case(cid)
    files = {"video": ("skeleton.mp4", "video/mp4"), "chart": ("chart.png", "image/png"),
             "series": ("chart.json", "application/json")}
    if slot not in SLOTS or kind not in files:
        raise HTTPException(404)
    name, mt = files[kind]
    p = os.path.join(sdir(cid, slot), name)
    if not os.path.exists(p):
        raise HTTPException(404, "文件不存在或已过期")
    return FileResponse(p, media_type=mt)


@app.get("/healthz")
def healthz():
    return dict(ok=True)


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="static")
