from pathlib import Path

import pandas as pd
import pytest

from app.services import h4982 as engine, paired_desk as desk, transition
from app.services.history_compare import mark_holds, HOLDS

DAY = "2026-12-24"
FOLDER = Path(__file__).resolve().parents[2]/"research/output/forward_data"
BASE = desk.read(FOLDER/"paired_v1"/f"{DAY}.json")
BARS = {s: dict(close=p, open=p, split_factor=1, dividend=0.)
        for s,p in zip(engine.MODELS["X125"], [38.77,54.49,33.74])}
SIGNAL = dict(SOXL=0., TQQQ=.25265, UGL=.25)


def test_switch_with_overlap_and_no_duplicate_instructions():
    old, book = transition.inherit(BASE, BARS)
    prices = desk.load_prices(FOLDER/DAY, DAY, DAY)
    v = transition.switch_plan(old, book, prices, BARS, SIGNAL, DAY)
    assert v["nav"] == pytest.approx(BASE["views"]["A5"]["nav"])
    assert set(old["core"]) == {"GDXU","TECL","EDC"}
    assert set(book["positions"]) == {"TQQQ","UGL"}
    assert [(a["symbol"],a["quantity"]) for a in v["actions"]] == [("UGL",97)]
    assert "GDXU 继续持有" in transition.reminder(v)
    assert len(BASE["books"]["A5"]["core"]) == 5
    assert not old["actions"]


def test_exit_only_fifo_with_protection_and_expiry():
    old, book = transition.inherit(BASE, BARS)
    prices = desk.load_prices(FOLDER/DAY, DAY, DAY)
    old["core"]["GDXU"]["first"] = "2026-01-01"
    old["core"]["TECL"].update(armed=True, peak=200.)
    book["cash"] = 0.
    v = transition.switch_plan(old, book, prices, BARS, dict(SOXL=.75,TQQQ=.1,UGL=.25), DAY)
    assert {a["symbol"] for a in old["actions"]} == {"GDXU","TECL"}
    assert all(a["side"] == "sell" for a in v["actions"])
    assert "GDXU 拟卖出 最早一笔" in transition.reminder(v)
    desk.execute(old, prices, "2026-12-28")
    assert len(old["core"]["GDXU"]["lots"]) == 3
    assert old["cash"] > 0 and book["cash"] == 0


def test_models_and_guardrails():
    s = pd.Series(range(100,400), dtype=float)
    q = s*0+100
    w = {n:engine.signals(s,q,q,n).iloc[-1] for n in engine.MODELS}
    assert w["X125"].SOXL == pytest.approx(.75)
    assert w["X125"].average == s.tail(125).mean()
    assert w["H4982"].average == s.tail(150).mean()
    assert w["H2099"].SOXL == w["H2099"].USD == pytest.approx(.375)
    assert w["H2099"].band == .1
    b = engine.start()
    b["cash"] = 9000.
    v = engine.plan(b, BARS, w["X125"].to_dict(), 36000.)
    assert sum(a["limit"]*a["quantity"] for a in v["actions"] if a["symbol"]!="UGL") <= 2250
    assert sum(a["limit"]*a["quantity"] for a in v["actions"]) <= 7200


def test_next_open_settles_once(tmp_path, monkeypatch):
    import shutil
    folder = tmp_path/"paired_v1"
    folder.mkdir()
    shutil.copy(FOLDER/"paired_v1"/f"{DAY}.json", folder)
    prices = desk.load_prices(FOLDER/DAY, DAY, DAY)
    prices["GDXU"] = (50.,prices["GDXU"][1],21.,.2)
    monkeypatch.setattr(desk, "load_prices", lambda *_: prices)
    transition.record_switch(tmp_path, [DAY], [BARS], SIGNAL, "2026-12-28")
    before = desk.read(tmp_path/"switch_v1"/f"{DAY}.json")
    assert before["old"]["actions"][0]["symbol"] == "GDXU"
    for _ in range(2):
        transition.record_switch(tmp_path, [DAY,"2026-12-28"], [BARS,BARS], SIGNAL, "2026-12-29")
    after = desk.read(tmp_path/"switch_v1"/"2026-12-28.json")
    assert len(after["old"]["core"]["GDXU"]["lots"]) == 3
    assert after["old"]["cash"] == 0
    assert after["book"]["cash"] == pytest.approx(before["book"]["cash"]+sum(
        t["amount"]*(.999 if t["side"]=="sell" else -1.001) for t in after["view"]["fills"]))
    assert not after["old"]["actions"]


def test_hold_monitors_do_not_rebalance():
    days = ["d0","d1","d2"]
    frames = {s:pd.DataFrame(dict(open=[10.,10.,10.],close=[10.,10.,10.]))
              for weights in HOLDS.values() for s in weights}
    frames["SOXL"]["close"] = [10.,20.,30.]
    values = mark_holds(frames, days, {"cutoff":"d0"})
    assert values["d2"]["B3"]["SOXL"] == pytest.approx(.30*45000*3/1.001)
    assert values["d2"]["B4"]["SOXL"] == pytest.approx(.25*45000*3/1.001)
