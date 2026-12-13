"""Isolated paper replays. No ledger writes, signals or order export."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.execution_research import FX, CapitalPolicy, ExecutionRule, load_arrays, simulate

START = "2026-12-14"
CAPITAL = 45_000.
RULE = ExecutionRule(buy_score=0, add_drop=.05, buy_gap_days=3, sell_score=20,
                     profit_target=.50, max_hold_days=90, sell_gap_days=1,
                     reentry_days=7, exit_mode="trail", trailing_drop=.10)
CASES = (("A", False, 90), ("B", False, 120), ("C", True, 90), ("D", True, 120))


def replay(data, start, dynamic, expiry):
    """Before each open all buys share the previous close's NAV basis."""
    dates, symbols = data["dates"], data["symbols"]
    first = int(dates.searchsorted(pd.Timestamp(start)))
    if not 0 < first < len(dates):
        raise ValueError("No complete signal before start")
    nav = cash = peak = CAPITAL
    dd = fees = exposure = 0.
    fills = cycles = 0
    book, flat, curve = {}, {}, []
    for i in range(first, len(dates)):
        day, prev = dates[i], dates[i-1]
        price, close, score = data["open"][i], data["close"][i-1], data["score"][i-1]
        if not np.isfinite(score).all():
            raise ValueError("Incomplete trial score")
        budget = (nav if dynamic else CAPITAL) * .05
        sold = set()
        for j, p in list(book.items()):
            lots = p["lots"]
            p["peak"] = max(p["peak"], close[j])
            p["armed"] |= bool(score[j] >= 20 or close[j] / (p["cost"] / p["qty"]) - 1 >= .5)
            due = (prev - p["first"]).days >= expiry
            if not due and not (p["armed"] and close[j] <= p["peak"] * .9 and
                                (p["exit"] is None or (prev - p["exit"]).days >= 1)):
                continue
            qty, cost = lots.pop(0)
            gross = qty * price[j]
            fee = gross * .001
            cash += gross - fee
            fees += fee
            fills += 1
            p["qty"] -= qty
            p["cost"] -= cost
            p["exit"] = day
            sold.add(j)
            if not lots:
                del book[j]
                flat[j] = day
                cycles += 1
        for j in sorted(range(len(symbols)), key=lambda k: (score[k], symbols[k])):
            if score[j] > 0 or j in sold or cash + 1e-9 < budget:
                continue
            if j in book:
                p = book[j]
                if (p["exit"] is not None or len(p["lots"]) >= 4 or
                        (prev - p["last"]).days < 3 or close[j] > p["entry"] * .95):
                    continue
            else:
                if len(book) >= 5 or (j in flat and (prev - flat[j]).days < 7):
                    continue
                p = book[j] = dict(lots=[], first=day, peak=price[j], armed=False,
                                   qty=0., cost=0., exit=None)
            gross = budget / 1.001
            qty = gross / price[j]
            p["lots"].append((qty, budget))
            p["entry"], p["last"] = price[j], day
            p["qty"] += qty
            p["cost"] += budget
            fills += 1
            cash -= budget
            fees += budget - gross
        nav = cash + sum(p["qty"] * data["close"][i, j] for j, p in book.items())
        if cash < -1e-7 or not np.isfinite(nav) or nav <= 0:
            raise ValueError("Invalid capital")
        exposure += 1 - cash / nav
        peak = max(peak, nav)
        dd = min(dd, nav / peak - 1)
        curve.append(float(nav))
    return dict(curve=curve, total=100*(nav/CAPITAL-1), drawdown=dd*100,
                exposure=100*exposure/len(curve), trades=fills, cycles=cycles, fees=fees)


def compare(data, start):
    rows = []
    for key, dynamic, expiry in CASES:
        row = replay(data, start, dynamic, expiry)
        if not dynamic:
            from dataclasses import replace
            reference = simulate(data, replace(RULE, max_hold_days=expiry), start=start,
                                 capital=CapitalPolicy(initial_usd=CAPITAL, reserve_hkd=0), detail=True)
            np.testing.assert_allclose(row["curve"], [v["equity_hkd"]/FX for v in reference["daily"]],
                                       rtol=0, atol=1e-6)
            if row["trades"] != reference["metrics"]["trade_count"]:
                raise ValueError("Trial execution drift")
        row["curve"] = [round(x, 2) for x in row["curve"]]
        rows.append(dict(key=key, **row))
    dates = [str(d.date()) for d in data["dates"] if d >= pd.Timestamp(start)]
    return dict(start=dates[0], dates=dates, rows=rows, symbols=list(data["symbols"]))


def export_trials():
    full = load_arrays()
    keep = [i for i, s in enumerate(full["symbols"]) if s != "DFEN"]
    clean = {key: full[key][:, keep] for key in ("open", "close", "score")}
    clean.update(dates=full["dates"], symbols=[full["symbols"][i] for i in keep])
    cutoff = str(full["dates"][-1].date())
    windows = {str(year): compare(clean, f"{year}-01-01") for year in (2022, 2024, 2026)}
    if cutoff >= START:
        windows["forward"] = compare(full, START)
    return dict(cutoff=cutoff, activation=START, windows=windows)
