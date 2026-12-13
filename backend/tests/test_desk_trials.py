from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.services.market_data import MarketDataError, normalize_tecl_history
from app.services.strategy_trials import compare, replay


def test_distribution_preserves_returns_and_requires_evidence():
    days = [date(2026, 12, 9), date(2026, 12, 10)]
    frame = pd.DataFrame(dict(close=[111.54, 78.01], adjusted_close=[91.978, 78.01],
                              split_factor=[1., 1.]), index=days)
    payload = dict(meta=dict(symbol="TECL", currency="USD", exchangeTimezoneName="America/New_York"),
                   events={"dividends": {"x": {"date": 1796913000, "amount": 19.562}}})
    result = normalize_tecl_history(frame, payload)
    np.testing.assert_allclose(frame.adjusted_close.pct_change(), result.adjusted_close.pct_change())
    assert result.close.equals(frame.close)
    assert result.adjusted_close.iloc[0] == pytest.approx(111.54)
    with pytest.raises(MarketDataError):
        normalize_tecl_history(frame.assign(adjusted_close=frame.close), payload)
    payload["events"] = {}
    with pytest.raises(MarketDataError):
        normalize_tecl_history(frame, payload)


def test_fixed_trials_match_engine_and_nav_uses_prior_close():
    data = dict(dates=pd.date_range("2026-12-01", periods=3), symbols=["A", "B"],
                open=np.full((3, 2), 100.), close=np.array([[100.,100.],[120.,100.],[120.,150.]]),
                score=np.array([[-1.,1.],[-1.,-1.],[-1.,-1.]]))
    rows = compare(data, "2026-12-02")["rows"]
    assert [x["trades"] for x in rows] == [2]*4
    first = 45000-2250+2250/1.001*1.2
    assert rows[2]["curve"][1] == pytest.approx(first+first*.05*(1.5/1.001-1), abs=.006)
    assert rows[0]["curve"][1] < rows[2]["curve"][1]
    data["score"][0,0] = np.nan
    with pytest.raises(ValueError):
        replay(data, "2026-12-02", False, 90)
