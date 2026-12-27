"""Independent trailing replays using the same decisions as the daily desk."""
import json
from datetime import timedelta

import numpy as np
import pandas as pd

from app.services.execution_research import FX, CapitalPolicy, load_arrays, simulate
from app.services.paired_desk import CAL, CORE, RULES, execute, plan, read
from app.services.market_data import YahooChartProvider
from app.services.public_history import PublicHistoryProvider
from app.services.research_cockpit import benchmark_frame, input_frame
from app.services.strategy_trials import CAPITAL, RULE

HOLDS = {"classic": {"QLD": .4, "TQQQ": .3, "SOXL": .3},
         "equal": {"TQQQ": .25, "UPRO": .25, "SOXL": .25, "UDOW": .25}}


def checked(frame, dates):
    frame = frame.copy()
    frame.index = pd.to_datetime(frame.index)
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("Invalid daily series")
    frame = frame.loc[dates, ["open", "close", "adjusted_close"]]
    if (not np.isfinite(frame.to_numpy()).all() or (frame <= 0).any().any()
            or (frame.adjusted_close.pct_change().abs() > .5).any()):
        raise ValueError("Unverified history")
    return pd.DataFrame({"open": frame.open*frame.adjusted_close/frame.close,
                         "close": frame.adjusted_close})


def external(symbol, dates):
    for provider in (YahooChartProvider(), PublicHistoryProvider()):
        try:
            f = provider.history(symbol, dates[0].date()-timedelta(days=7), dates[-1].date())
            return checked(f, dates)
        except Exception:
            continue
    raise ValueError("Missing full history for "+symbol)


def passive(weights, prices, first):
    return sum(w*prices[s].close.iloc[first:].to_numpy()/(prices[s].open.iloc[first]*1.001)
               for s, w in weights.items())*CAPITAL


def replay(name, days, bars, slots, proxies, first):
    b = dict(core={}, flat={}, cash=CAPITAL/2, moving=False, actions=[],
             trend=[dict(cash=CAPITAL/8, qty=0., cost=0.) for _ in range(4)])
    curve = []
    for i in range(first, len(days)):
        plan(name, b, bars[i-1], days[i-1], slots[i], proxies[i-1])
        execute(b, bars[i], days[i])
        nav = b["cash"]+sum(sum(q for q, _ in p["lots"])*bars[i][s][1] for s, p in b["core"].items())
        nav += sum(t["cash"]+t["qty"]*bars[i]["SOXL"][1] for t in b["trend"])
        curve.append(nav)
    return curve


def mark_holds(prices, days, previous):
    """Carry component values forward at adjusted close, without rebalancing."""
    prior = previous["cutoff"]
    ledger = previous.get("holds", {prior: {}})
    start = days.index(prior)+1
    for i in range(start, len(days)):
        last = ledger[days[i-1]]
        today = {}
        for name, key in (("B3", "classic"), ("B4", "equal")):
            today[name] = {}
            for s, weight in HOLDS[key].items():
                frame = prices[s]
                if last:
                    units = last[name][s]/frame.close.iloc[i-1]
                else:
                    units = CAPITAL*weight/(frame.open.iloc[i]*1.001)
                today[name][s] = float(units*frame.close.iloc[i])
        ledger[days[i]] = today
    return ledger


def histories(fetch=external, previous=None):
    data = load_arrays()
    end = data["dates"][-1]
    start = end-pd.DateOffset(years=5)
    dates = CAL.valid_days(start-pd.Timedelta(days=230), end).tz_localize(None)
    if not data["dates"][data["dates"] >= dates[0]].equals(dates):
        raise ValueError("Missing core session")
    days = dates.strftime("%Y-%m-%d").tolist()
    slots = (pd.Series(dates).groupby(dates.to_period("M")).cumcount()+1).tolist()
    frames = {s: input_frame(s).loc[dates] for s in CORE+["SOXL"]}
    bars = [{} for _ in days]
    for s, f in frames.items():
        vol = f.close.pct_change().rolling(20).std()*np.sqrt(252)
        values = np.column_stack([f.open, f.close, f.without_long, vol])
        if not np.isfinite(values[dates.searchsorted(start)-1:]).all():
            raise ValueError("Incomplete "+s)
        for bar, row in zip(bars, values, strict=True):
            bar[s] = tuple(map(float, row))
    proxy = fetch("SOXX", dates).close
    proxies = [proxy.iloc[max(0, i-124):i+1] for i in range(len(days))]
    prices = {**frames, "UDOW": fetch("UDOW", dates), "QLD": checked(benchmark_frame("QLD"), dates)}
    windows = {}
    for n in range(1, 6):
        first = int(dates.searchsorted(end-pd.DateOffset(years=n)))
        control = simulate(data, RULE, start=days[first], detail=True,
                           capital=CapitalPolicy(initial_usd=CAPITAL, reserve_hkd=0))
        curves = {k: replay(k, days, bars, slots, proxies, first) for k in RULES}
        curves["legacy"] = [x["equity_hkd"]/FX for x in control["daily"]]
        curves.update({k: passive(w, prices, first) for k, w in HOLDS.items()})
        if any(len(c) != len(days)-first or not np.all(np.isfinite(c)) or min(c) <= 0 for c in curves.values()):
            raise ValueError("Invalid simulation output")
        windows[str(n)] = dict(dates=days[first:], curves={k: np.round(c, 2).tolist() for k,c in curves.items()})
    holds = mark_holds(prices, days, previous) if previous else {days[-1]: {}}
    return dict(cutoff=days[-1], initial=CAPITAL, windows=windows, holds=holds)


def refresh(root, day):
    # A failed independent history download must never block the daily plan.
    path = root/"research/output/forward_data/history_compare_v1.json"
    try:
        previous = read(path) if path.exists() else None
        if previous and previous["cutoff"] == day:
            return
        result = histories(previous=previous)
        if result["cutoff"] != day:
            raise ValueError("Cutoff mismatch")
        path.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False), encoding="utf8")
    except Exception as exc:
        print("::warning::Historical comparison retained at last validated date", type(exc).__name__)
