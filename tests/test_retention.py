import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "app"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import main
    monkeypatch.setattr(main, "CASES_DIR", str(tmp_path))
    monkeypatch.setattr(main, "cases", {})
    return main


def stamp(date):
    return datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()


@pytest.mark.parametrize("start,end", [
    ("2023-11-30", "2024-02-29"),
    ("2024-11-30", "2025-02-28"),
    ("2025-01-31", "2025-04-30"),
    ("2025-07-12", "2025-10-12"),
])
def test_calendar_months(service, start, end):
    assert service.result_expiry(stamp(start)) == stamp(end)


@pytest.mark.parametrize("restart", [True, False])
def test_independent_expiry(service, tmp_path, monkeypatch, restart):
    cid = service.create_case()["case_id"]
    folder = tmp_path / cid
    for slot, date in [("arm_down", "2025-01-31"), ("walk_side", "2025-02-01")]:
        output = folder / "slots" / slot
        output.mkdir(parents=True)
        for name in ["skeleton.mp4", "chart.json", "result.json"]:
            (output / name).touch()
        os.utime(output / "result.json", (stamp(date),)*2)
        service.set_slot(cid, slot, status="done")
    raw = folder / "raw" / "sit_stand.mp4"
    raw.parent.mkdir()
    raw.touch()
    os.utime(raw, (stamp("2025-04-28"),)*2)
    service.set_slot(cid, "sit_stand", status="uploaded")
    if restart:
        service.cases.clear()
    monkeypatch.setattr(service.time, "time", lambda: stamp("2025-04-30"))
    service.purge()
    assert not raw.exists()
    assert not (folder / "slots/arm_down").exists()
    assert (folder / "slots/walk_side/skeleton.mp4").exists()
    slots = json.loads((folder / "case.json").read_text())["slots"]
    assert slots["arm_down"]["status"] == slots["sit_stand"]["status"] == "empty"
    assert slots["walk_side"]["status"] == "done"
    assert service.get_case(cid)["slots"] == slots
