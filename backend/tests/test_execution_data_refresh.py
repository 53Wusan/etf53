from datetime import date

import pandas as pd
import pytest

from app.services import execution_data_refresh as refresh


SESSION = date(2026, 10, 6)


@pytest.mark.parametrize("primary_problem", [None, "missing", "overlap"])
def test_validated_symbol_falls_back_only_after_primary_fails(monkeypatch, primary_problem):
    public_day = date(2026, 10, 5) if primary_problem == "missing" else SESSION
    public = pd.DataFrame(index=[public_day])
    yahoo = pd.DataFrame(index=[SESSION])
    monkeypatch.setattr(refresh.PublicHistoryProvider, "history", lambda *_: public)

    def fallback(*_):
        if primary_problem is None:
            pytest.fail("valid primary source must not use fallback")
        return yahoo

    def prepare(symbol, history, *_):
        if primary_problem == "overlap" and history is public:
            raise ValueError("overlap drift")
        return ("input", None, {})

    monkeypatch.setattr(refresh.YahooChartProvider, "history", fallback)
    monkeypatch.setattr(refresh, "_prepare", prepare)

    history, prepared, errors = refresh._validated_symbol("TQQQ", SESSION, None, None, None, None)

    assert prepared == ("input", None, {})
    assert history.index[-1] == pd.Timestamp(SESSION)
    if primary_problem is None:
        assert history is public and not errors
    else:
        assert history.attrs["provider"] == "yahoo"
        assert set(errors) == {refresh.PublicHistoryProvider.name}


def test_partial_refresh_preserves_snapshot_and_returns_valid_symbols(monkeypatch, tmp_path):
    root = tmp_path / "research/output"
    config = tmp_path / "research/configs/no_yinn_paper_v1.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}")
    forward = root / "forward_data"
    forward.mkdir(parents=True)
    pointer = forward / "latest.json"
    previous_date = "2026-10-05"
    pointer.write_text('{"date": "2026-10-05"}')

    frame = pd.DataFrame(
        {"close": [100.0, 104.0], "raw_close": [100.0, 104.0], "without_long": [9.0, 12.0]},
        index=pd.to_datetime([previous_date, SESSION]),
    )
    monkeypatch.setattr(refresh, "INPUT_SYMBOLS", ("TQQQ", "TECL"))
    monkeypatch.setattr(refresh, "BENCHMARK_SYMBOLS", ())
    monkeypatch.setattr(refresh, "last_completed_us_session", lambda: SESSION)
    monkeypatch.setattr(refresh, "_research_output", lambda: root)
    monkeypatch.setattr(refresh, "_active_data", lambda: (forward / previous_date, previous_date, False))
    monkeypatch.setattr(
        refresh, "_validated_symbol",
        lambda symbol, *_: (frame, (frame, None, {}), {}) if symbol == "TQQQ"
        else (None, None, {"primary": "invalid", "fallback": "missing"}),
    )

    result = refresh.refresh()

    assert result["status"] == "partial"
    assert set(result["failed_symbols"]) == {"TECL"}
    assert set(result["items"]) == {"TQQQ"}
    assert result["items"]["TQQQ"]["history"]["points"][-1]["date"] == SESSION.isoformat()
    assert pointer.read_text() == '{"date": "2026-10-05"}'
    assert not (forward / SESSION.isoformat()).exists()
