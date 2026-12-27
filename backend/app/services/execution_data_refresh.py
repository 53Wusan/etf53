"""Independent research refresh; preserves every already-published historical input."""

from __future__ import annotations

import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from app.services.market_data import MarketDataError, YahooChartProvider
from app.services.public_history import PublicHistoryProvider
from app.services.research_cockpit import (
    BENCHMARK_SYMBOLS,
    INPUT_SYMBOLS,
    _active_data,
    _research_output,
    input_frame,
)
from app.services.research_data_refresh import (
    FROZEN_CUTOFF,
    OVERLAP_START,
    _append_fetched,
    _hash,
    _read_csv,
    calculate_inputs,
    last_completed_us_session,
)


def _published_units(symbol, combined):
    """The Dec 23 snapshot preceded the provider's ex-date revision.

    Compare like-for-like on the frozen book, never change raw bars or
    remove future dividends. The whole-share H4982 ledger uses raw quotes.
    """
    reviewed = {"TQQQ": (52.08, 53.72, .195), "UPRO": (121.76, 124.15, .484)}
    prev, ex = pd.Timestamp("2026-12-22"), pd.Timestamp("2026-12-23")
    if symbol not in reviewed or ex not in combined.index:
        return combined
    before, close, dividend = reviewed[symbol]
    pair = combined.loc[[prev, ex]]
    unit = pair.adjusted_close / pair.close
    ratio = unit.iloc[0] / unit.iloc[1]
    if (not np.allclose(pair.close, [before, close], atol=.005, rtol=0)
            or pair.split_factor.iloc[1] != 1
            or not np.isclose(ratio, 1-dividend/before, atol=.000015, rtol=0)):
        raise ValueError(f"{symbol} 12 月 23 日除息比例未核验")
    result = combined.copy()
    result.loc[ex:, "adjusted_close"] *= ratio
    return result


def _prepare(symbol, history, completed, root, config, active, cutoff):
    frames, benchmarks, audit = {}, {}, {}
    if symbol in INPUT_SYMBOLS:
        base_path = root / "requested_universe_reduction/snapshots" / f"{symbol}_snapshot.csv"
        if (
            symbol in config["snapshot_sha256"]
            and _hash(base_path) != config["snapshot_sha256"][symbol]
        ):
            raise RuntimeError(f"{symbol} 冻结原始快照哈希改变")
        base = _read_csv(base_path)
        combined, factor = _append_fetched(base, history, symbol, completed)
        if cutoff >= "2026-12-23":
            combined = _published_units(symbol, combined)
        calculated = calculate_inputs(combined, config["indicator_parameters"])
        frozen = _read_csv(root / "requested_universe_reduction" / f"{symbol}_inputs.csv")
        for column in frozen.columns:
            np.testing.assert_allclose(
                calculated.loc[:FROZEN_CUTOFF, column],
                frozen[column],
                atol=1e-8,
                rtol=0,
                equal_nan=True,
            )
        previous = input_frame(symbol)
        common = calculated.index.intersection(previous.index)
        price_error = max(
            float((calculated.loc[common, c] / previous.loc[common, c] - 1).abs().max())
            for c in ("open", "close")
        )
        score_error = float(
            (calculated.loc[common, "without_long"] - previous.loc[common, "without_long"])
            .abs()
            .max()
        )
        if price_error > 0.002 or score_error > 0.1:
            raise ValueError(
                f"{symbol} 公共源与已发布快照偏差超限: 价格{price_error:.6g}, 指数{score_error:.6g}"
            )
        # Anchor the new adjusted-price numeraire to the most recent immutable
        # close, not merely the original frozen date. No spurious return at
        # a provider switch; all subsequent returns retain the new source ratio.
        continuity = float(
            previous.iloc[-1].close / combined.loc[previous.index[-1], "adjusted_close"]
        )
        combined.loc[combined.index > previous.index[-1], "adjusted_close"] *= continuity
        committed_extra = common[common > pd.Timestamp(FROZEN_CUTOFF)]
        combined.loc[committed_extra, "adjusted_close"] = previous.loc[committed_extra, "close"]
        calculated = calculate_inputs(combined, config["indicator_parameters"])
        # Do not revise old trades or the formal paper ledger. Preserve all old
        # signal columns exactly, while recording independent source differences.
        for column in (
            "open",
            "close",
            "without_long",
            "without_long_rank",
            "without_long_partial_rank",
        ):
            calculated.loc[common, column] = previous.loc[common, column]
        calculated["raw_close"] = combined.close
        frames[symbol] = calculated
        audit[symbol] = {
            "adjustment_factor": factor,
            "overlap_price_relative_error": price_error,
            "overlap_score_absolute_error": score_error,
            "continuity_factor": continuity,
            "preserved_through": cutoff,
            "new_rows": int((calculated.index > pd.Timestamp(cutoff)).sum()),
            "source_url": history.attrs.get("source_url"),
        }
    if symbol in BENCHMARK_SYMBOLS:
        base = _read_csv(root / "benchmark_qld_tqqq_soxl" / f"{symbol}_snapshot.csv")
        benchmarks[symbol], _ = _append_fetched(base, history, symbol, completed)
        if active:
            old = _read_csv(active / f"{symbol}_benchmark_snapshot.csv")
            continuity = float(
                old.iloc[-1].adjusted_close
                / benchmarks[symbol].loc[old.index[-1], "adjusted_close"]
            )
            benchmarks[symbol].loc[
                benchmarks[symbol].index > old.index[-1], "adjusted_close"
            ] *= continuity
            benchmarks[symbol].loc[old.index, old.columns] = old

    return frames.get(symbol), benchmarks.get(symbol), audit.get(symbol)


def _validated_symbol(symbol, completed, root, config, active, cutoff):
    errors = {}
    for provider in (PublicHistoryProvider(), YahooChartProvider()):
        try:
            history = provider.history(symbol, OVERLAP_START, completed)
            history.index = pd.to_datetime(history.index)
            if pd.Timestamp(completed) not in history.index:
                raise MarketDataError(f"缺少 {completed} 完整日线")
            if isinstance(provider, YahooChartProvider):
                history.attrs["source_url"] = f"https://finance.yahoo.com/quote/{symbol}/history/"
            history.attrs["provider"] = provider.name
            prepared = _prepare(symbol, history, completed, root, config, active, cutoff)
            return history, prepared, errors
        except (MarketDataError, ValueError) as exc:
            errors[provider.name] = str(exc)
    return None, None, errors


def refresh() -> dict:
    completed = last_completed_us_session()
    root = _research_output()
    active, cutoff, _ = _active_data()
    if active and cutoff == completed.isoformat():
        return json.loads((active / "manifest.json").read_text(encoding="utf-8"))
    output_root = root / "forward_data"
    config = json.loads(
        (root.parents[1] / "research/configs/no_yinn_paper_v1.json").read_text(encoding="utf-8")
    )
    symbols = tuple(dict.fromkeys((*INPUT_SYMBOLS, *BENCHMARK_SYMBOLS)))
    fetched, frames, benchmarks, audit, failures = {}, {}, {}, {}, {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            pool.submit(_validated_symbol, symbol, completed, root, config, active, cutoff): symbol
            for symbol in symbols
        }
        for future in as_completed(futures):
            symbol = futures[future]
            history, prepared, errors = future.result()
            if prepared is None:
                failures[symbol] = errors
                continue
            fetched[symbol] = history
            frame, benchmark, details = prepared
            if frame is not None:
                frames[symbol] = frame
                audit[symbol] = {**details, "rejected_sources": errors}
            if benchmark is not None:
                benchmarks[symbol] = benchmark

    if failures:
        if not frames:
            raise MarketDataError(f"无可发布的行情: {failures}")
        # A partial refresh is published separately. The canonical pointer and all
        # inputs consumed by the ledger retain their last fully validated session.
        from app.services.execution_research import history_view

        partial = {
            "status": "partial",
            "target_date": completed.isoformat(),
            "last_complete_date": cutoff,
            "failed_symbols": failures,
            "items": {},
        }
        for symbol in INPUT_SYMBOLS:
            if symbol not in frames:
                continue
            frame = frames[symbol]
            row, previous = frame.iloc[-1], frame.iloc[-2]
            partial["items"][symbol] = {
                "date": completed.isoformat(),
                "score": float(row.without_long) if np.isfinite(row.without_long) else None,
                "adjusted_close": float(row.close), "raw_close": float(row.raw_close),
                "price_change_pct": float((row.close / previous.close - 1) * 100),
                "previous_score": float(previous.without_long) if np.isfinite(previous.without_long) else None,
                "history": history_view(symbol, 0, frame=frame),
            }
        return partial

    # The frozen reader expects directories named by ISO date. A new date is
    # immutable; stop rather than overwrite an existing published snapshot.
    final_dir = output_root / completed.isoformat()
    if final_dir.exists():
        raise ValueError("最新完整交易日已有快照，不覆盖已发布目录")
    with tempfile.TemporaryDirectory(prefix="stage-public-", dir=output_root) as stage_name:
        stage = Path(stage_name)
        for symbol, frame in frames.items():
            frame.to_csv(stage / f"{symbol}_inputs.csv", index_label="date")
        for symbol, frame in benchmarks.items():
            frame.to_csv(stage / f"{symbol}_benchmark_snapshot.csv", index_label="date")
        for symbol, frame in fetched.items():
            frame.to_csv(stage / f"{symbol}_public_snapshot.csv", index_label="date")
        manifest = {
            "strategy_version": config["name"],
            "frozen_cutoff": FROZEN_CUTOFF.isoformat(),
            "latest_completed_session": completed.isoformat(),
            "market_last_completed_session": completed.isoformat(),
            "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "retrospective_backfill": True,
            "provider": "+".join(sorted({frame.attrs.get("provider", PublicHistoryProvider.name) for frame in fetched.values()})),
            "source_by_symbol": {symbol: frame.attrs.get("provider", PublicHistoryProvider.name) for symbol, frame in fetched.items()},
            "previous_snapshot": cutoff,
            "symbols": list(symbols),
            "audit": audit,
        }
        (stage / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.rename(stage, final_dir)
    pointer_tmp = output_root / "latest-execution.tmp"
    pointer_tmp.write_text(json.dumps({"date": completed.isoformat()}), encoding="utf-8")
    os.replace(pointer_tmp, output_root / "latest.json")
    return manifest


if __name__ == "__main__":
    try:
        print(json.dumps(refresh(), ensure_ascii=False))
    except (ValueError, MarketDataError) as exc:
        raise SystemExit(str(exc)) from exc
