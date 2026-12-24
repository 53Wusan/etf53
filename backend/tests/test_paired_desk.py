from copy import deepcopy
from pathlib import Path

import pandas as pd
import pytest

from app.services import paired_desk as desk

FOLDER = Path(__file__).resolve().parents[2]/"research/output/forward_data"
BASE = desk.read(FOLDER/"paired_v1/2026-12-23.json")
PRICES = desk.load_prices(FOLDER/desk.START, desk.START, desk.START)


def test_seed_and_holiday():
    assert desk.sessions("2026-12-24")[0] == "2026-12-28"
    assert desk.sessions("2026-12-31")[2] == 1
    assert BASE["books"]["K35"] == BASE["books"]["A5"]
    for b in BASE["books"].values():
        assert not b["actions"] and len(b["core"]) == 5
        assert sum(t["cash"] for t in b["trend"]) == pytest.approx(7373.64219)
        assert b["cash"] == 0
    assert BASE["views"]["legacy"]["nav"] == BASE["views"]["K35"]["nav"]


def test_scheduled_buy_then_trim_and_halt():
    b = deepcopy(BASE["books"]["K35"])
    series = pd.Series(range(1, 254))
    desk.plan("K35", b, PRICES, desk.START, 1, series)
    assert len(b["actions"]) == 1 and b["actions"][0]["slot"] == 0
    fills = desk.execute(b, PRICES, "2026-12-24")
    assert fills[0]["side"] == "buy" and b["trend"][0]["cash"] >= -1e-6
    prices = {**PRICES, "SOXL": (20., 3000., 1., .6)}
    v = desk.plan("K35", b, prices, "2026-12-24", 6, series)
    assert len(v["actions"]) == 1
    a = v["actions"][0]
    assert (b["trend"][0]["qty"]+a["delta"])*3000 == pytest.approx(v["nav"]*.315)
    desk.plan("K35", b, prices, "2026-12-24", 6, None)
    assert not b["actions"]


def test_old_lot_expiry_and_migration():
    b = deepcopy(BASE["books"]["A5"])
    old = b["core"]["TQQQ"]
    old["first"] = "2026-01-01"
    series = pd.Series(range(254, 0, -1))
    desk.plan("A5", b, PRICES, desk.START, 2, series)
    assert [a["symbol"] for a in b["actions"]] == ["TQQQ"]
    qty = old["lots"][0][0]
    assert desk.execute(b, PRICES, "2026-12-24")[0]["quantity"] == qty
    assert len(old["lots"]) == 2
    desk.plan("A5", b, PRICES, "2026-12-24", 3, series)
    assert b["cash"] == 0 and b["trend"][0]["cash"] > 7374/4


def test_idempotent_without_download():
    desk.record(FOLDER.parents[2], {"data_date":desk.START})
