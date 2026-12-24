from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.services.history_compare import CAPITAL, HOLDS, checked, passive, replay


def test_hold_weights_first_open_and_no_rebalance():
    days = pd.date_range("2024-01-02", periods=3)
    prices = {s: pd.DataFrame(dict(open=[10, 10, 10], close=[10, 10, 10]), index=days)
              for s in ("TQQQ", "QLD", "UPRO", "SOXL", "UDOW")}
    prices["UDOW"]["close"] = [10, 20, 5]
    np.testing.assert_allclose(passive(HOLDS["equal"], prices, 0), np.array([1, 1.25, .875])*CAPITAL/1.001)
    np.testing.assert_allclose(passive(HOLDS["classic"], prices, 0), CAPITAL/1.001)


def test_missing_session_and_bad_quotes_rejected():
    days = pd.date_range("2024-01-02", periods=2)
    f = pd.DataFrame(dict(open=[10, 10], close=[10, 10], adjusted_close=[5, 6]), index=days)
    assert checked(f, days).open.tolist() == [5, 6]
    with pytest.raises(KeyError):
        checked(f.iloc[:1], days)
    f.iloc[1, 2] = 0
    with pytest.raises(ValueError):
        checked(f, days)


def test_no_future_price_or_same_day_signal():
    from app.services.paired_desk import CORE
    days = [str(date(2026, 12, i)) for i in (1, 2, 3)]
    bars = [{s: (10., 10., 30., .5) for s in CORE+["SOXL"]} for _ in days]
    bars[1]["TQQQ"] = (10., 10., -2., .4)
    bars[2]["TQQQ"] = (20., 21., 30., .4)
    proxy = [pd.Series(range(125))]*3
    result = replay("K35", days, bars, [1, 2, 3], proxy, 1)
    assert result[0] == CAPITAL
    assert result[1] == pytest.approx(CAPITAL+CAPITAL*.5*.09*(21/20/1.001-1))
