"""X125 and comparison portfolios. Same whole-share engine for trailing replays and signed-off close plans."""
from copy import deepcopy
import json
import math

import numpy as np
import pandas as pd

from app.services.market_data import YahooChartProvider

SYMBOLS = ("USD", "TQQQ", "UGL")
MODELS = {
    "X125": ("SOXL", "TQQQ", "UGL"),
    "H2099": ("USD", "SOXL", "TQQQ", "UGL"),
    "X30": ("SOXL", "TQQQ", "UGL"),
    "H4982": SYMBOLS,
}
CAPITAL = 45000.
FEE = SLIP = .001


def quotes(symbol, dates):
    f = YahooChartProvider().history(symbol, dates[0].date(), dates[-1].date())
    if f.attrs.get("instrument") != (symbol, "USD"):
        raise ValueError("Wrong instrument: "+symbol)
    f.index = pd.to_datetime(f.index)
    if not f.index.equals(dates):
        raise ValueError("Incomplete sessions: "+symbol)
    cols = f[["open", "close", "adjusted_close", "split_factor", "volume"]]
    if (not np.isfinite(cols).all().all() or (cols <= 0).any().any()
            or f.adjusted_close.pct_change().abs().max() > .8
            or (f.split_factor % 1 != 0).any()):
        raise ValueError("Invalid H4982 prices: "+symbol)
    # Yahoo quotes and payouts are expressed in final split units.
    f["dividend"] = 0.
    for day, amount in f.attrs["distributions"]:
        if pd.Timestamp(day) < dates[0]:
            continue
        if pd.Timestamp(day) not in dates or not math.isfinite(amount) or amount < 0:
            raise ValueError("Unexpected distribution")
        f.at[pd.Timestamp(day), "dividend"] += amount
    ratio = f.adjusted_close/f.close
    residual = (1-ratio.shift()/ratio)*f.close.shift()-f.dividend
    if residual.abs().max() > .001:
        raise ValueError("Unconfirmed distribution: "+symbol)
    factor = f.split_factor.shift(-1, fill_value=1.)[::-1].cumprod()[::-1]
    for key in ["open", "close", "dividend"]:
        f[key] *= factor
    return f


def signals(soxx, qqq, score, name="H4982"):
    mixed = name == "H2099"
    length, recovery = (15, 5) if mixed else (20, 10)
    target = .30 if name in ("X30", "H2099") else .35
    ma = soxx.rolling(150 if name == "H4982" else 125).mean()
    strength = (soxx > ma).rolling(length).mean()
    vol = soxx.pct_change().rolling(20).std()*math.sqrt(252)
    chip = .75*strength*(target/vol.clip(lower=.05)).clip(upper=1)
    nasdaq = np.minimum(.85-chip, (.30 if mixed else .45)*((score+5)/20).clip(0, 1))
    gold = (.96-chip-nasdaq).clip(0, .45 if mixed else .25)
    chips = MODELS[name][:-2]
    w = pd.DataFrame({s: chip/len(chips) for s in chips} | dict(TQQQ=nasdaq, UGL=gold)).rolling(5).mean()
    dd = 1-qqq/qqq.rolling(210 if mixed else 252, min_periods=1).max()
    ramp, steps = recovery, []
    for loss in dd:
        if loss >= .175:
            ramp = 0
        elif ramp or loss < .15:
            ramp = min(recovery, ramp+1)
        steps.append(ramp)
    for s in (*chips, "TQQQ"):
        w[s] *= np.array(steps)/recovery
    return w.assign(draw=dd, ramp=steps, vol=vol, above=strength*length, band=.10 if mixed else .075,
                    average=ma, last=soxx, score=score)


def start():
    return dict(cash=CAPITAL, due=[], positions={}, actions=[])


def execute(book, bars, day):
    cash = book["cash"]
    available = cash
    fills = []
    orders = {a["symbol"]: a for a in book["actions"]}
    for s in bars:
        bar = bars[s]
        pos = book["positions"].get(s, dict(quantity=0, cost=0.))
        split = int(bar["split_factor"])
        pos["quantity"] *= split
        if pos["quantity"] and bar["dividend"]:
            book["due"].append(dict(left=5, amount=pos["quantity"]*bar["dividend"]))
        if s not in orders:
            continue
        a = orders[s]
        buy = a["side"] == "buy"
        if buy and bar["open"] > a["limit"]/split:
            continue
        qty = a["quantity"]*split
        px = bar["open"]*(1+SLIP if buy else 1-SLIP)
        gross = qty*px
        if buy:
            paid = gross*(1+FEE)
            available -= paid
            cash -= paid
            pos["cost"] += paid
            pos["quantity"] += qty
        else:
            if qty > pos["quantity"]:
                raise ValueError("Short position")
            cash += gross*(1-FEE)
            pos["cost"] *= 1-qty/pos["quantity"]
            pos["quantity"] -= qty
        if pos["quantity"]:
            book["positions"][s] = pos
        else:
            del book["positions"][s]
        fills.append(dict(symbol=s, date=day, side=a["side"], quantity=qty, price=px,
                          amount=gross, fee=gross*FEE, reason=a["reason"]))
    if available < -1e-6 or cash < -1e-6:
        raise ValueError("Unfunded buy")
    for due in book["due"]:
        if due["left"] == 0:
            cash += due["amount"]
        due["left"] -= 1
    book["due"] = [x for x in book["due"] if x["left"] >= 0]
    book.update(actions=[], cash=cash)
    return fills


def plan(book, bars, signal, legacy_value=0.):
    rows, actions = [], []
    receivable = sum(x["amount"] for x in book["due"])
    nav = book["cash"]+receivable+legacy_value
    band = signal.get("band", .075)
    for s, pos in book["positions"].items():
        value = pos["quantity"]*bars[s]["close"]
        nav += value
        rows.append(dict(symbol=s, value=value, **pos))
    reserve = 0.
    for s in bars:
        price = bars[s]["close"]
        qty = book["positions"].get(s, {}).get("quantity", 0)
        want = signal[s]*nav
        delta = want-qty*price
        if want < 1e-7:
            order = -qty
        elif abs(delta) >= band*nav or (not qty and want >= .05*nav):
            order = max(-qty, int(math.copysign(math.floor(abs(delta)/price+1e-10), delta)))
        else:
            continue
        if order:
            reason = "目标归零" if want < 1e-7 else ("首次建仓" if not qty else f"偏差达到 {100*band:g} 个百分点")
            action = dict(symbol=s, quantity=abs(order), side="buy" if order > 0 else "sell",
                          reason=f"{reason} · 目标 {signal[s]:.1%}")
            if order > 0:
                action["limit"] = price*1.06
                reserve += order*action["limit"]*(1+SLIP)*(1+FEE)
            actions.append(action)
    budget = book["cash"]
    if legacy_value:
        # Count every residual lot towards risk. Never anticipate a sale at this open.
        risk = legacy_value+sum(r["value"] for r in rows if r["symbol"] != "UGL")
        room = max(0., .85*nav-risk)
        budget = min(budget, max(0., .96*nav-(nav-book["cash"]-receivable)))
        for a in actions:
            if a["side"] == "buy" and a["symbol"] != "UGL":
                a["quantity"] = min(a["quantity"], math.floor(room/a["limit"]))
                room = max(0., room-a["quantity"]*a["limit"])
        reserve = sum(a["quantity"]*a["limit"]*(1+SLIP)*(1+FEE) for a in actions if a["side"] == "buy")
    for a in actions:
        if a["side"] == "buy" and reserve > budget:
            a["quantity"] = math.floor(a["quantity"]*budget/reserve+1e-10)
        a["amount"] = a["quantity"]*bars[a["symbol"]]["close"]
    book["actions"] = [a for a in actions if a["quantity"]]
    return dict(nav=nav, cash=book["cash"], receivable=receivable, rows=rows, signal=signal,
                actions=book["actions"], closes={s: bars[s]["close"] for s in bars})


def inputs(folder, day, calendar, name="H4982", panel=None):
    symbols = MODELS[name]
    end = pd.Timestamp(day)
    dates = calendar.valid_days(end-pd.DateOffset(years=7), end).tz_localize(None)
    if dates[-1] != end:
        raise ValueError("Not a completed session")
    scores = pd.read_csv(folder/day/"TQQQ_inputs.csv", index_col="date", parse_dates=True).loc[dates]
    if panel is None:
        panel = {}
    for s in (*symbols, "SOXX", "QQQ"):
        if s not in panel:
            panel[s] = quotes(s, dates)
    for s in symbols:
        if s == "USD":
            continue
        check = pd.read_csv(folder/day/f"{s}_inputs.csv").iloc[-1]
        if check.date != day or not math.isclose(check.raw_close, panel[s].close.iloc[-1], abs_tol=.01):
            raise ValueError("Desk close mismatch: "+s)
    w = signals(panel["SOXX"].adjusted_close, panel["QQQ"].adjusted_close, scores.without_long, name)
    if not np.isfinite(w.iloc[252:]).all().all():
        raise ValueError("Incomplete H4982 signals")
    series = {s: panel[s][["open","close","dividend","split_factor"]].to_dict("records") for s in symbols}
    bars = [{s: series[s][i] for s in symbols} for i in range(len(dates))]
    return dates.strftime("%Y-%m-%d").tolist(), bars, w.to_dict("records")


def replay(days, bars, signals, first):
    book = start()
    values = []
    for i in range(first, len(days)):
        prior, today = bars[i-1], bars[i]
        # Historical split ratios are known at the open. Round in the
        # day's actual share units, with no use of the day's opening price.
        if any(today[s]["split_factor"] != 1 for s in today):
            prior, today = deepcopy(prior), deepcopy(today)
            for s in today:
                factor = int(today[s]["split_factor"])
                if s in book["positions"]:
                    book["positions"][s]["quantity"] *= factor
                prior[s]["close"] /= factor
                today[s]["split_factor"] = 1
        plan(book, prior, signals[i-1])
        execute(book, today, days[i])
        values.append(book["cash"]+sum(x["amount"] for x in book["due"])+sum(
            p["quantity"]*bars[i][s]["close"] for s,p in book["positions"].items()))
    return values


def advance(prev, days, bars, weights, nxt):
    book = deepcopy(prev["book"]) if prev else start()
    fills, skipped, gap = [], [], False
    if prev:
        first = days.index(prev["next"])
        if not first or days[first-1] != prev["day"]:
            raise ValueError("H4982 session gap")
        gap = first != len(days)-1
        for s in bars[first]:
            factor = math.prod(bar[s]["split_factor"] for bar in bars[first:])
            if not math.isclose(prev["view"]["closes"][s], bars[first-1][s]["close"]*factor, abs_tol=.01):
                raise ValueError("Previous raw close mismatch: "+s)
        for i in range(first, len(days)):
            pending = book["actions"]
            filled = execute(book, bars[i], days[i])
            fills.extend(filled)
            skipped.extend(a["symbol"] for a in pending if not any(t["symbol"] == a["symbol"] for t in filled))
    view = plan(book, bars[-1], weights[-1])
    view.update(fills=fills, skipped=skipped, gap=gap, since=prev["view"]["since"] if prev else days[-1])
    return dict(day=days[-1], next=nxt, book=book, view=view)


def record(folder, day, nxt, calendar):
    from app.services.transition import record_switch
    path = folder/"history_compare_v1.json"
    history = json.loads(path.read_text(encoding="utf8"))
    panel = {}
    for name in MODELS:
        dest = folder/(name.lower()+"_v1")
        dest.mkdir(exist_ok=True)
        file = dest/f"{day}.json"
        windows = [w for w in history["windows"].values() if history["cutoff"] == day and name not in w["curves"]]
        switch = name == "X125" and not (folder/"switch_v1"/file.name).exists()
        if file.exists() and not windows and not switch:
            continue
        days, bars, weights = inputs(folder, day, calendar, name, panel)
        if not file.exists():
            files = sorted(dest.glob("*.json"))
            prev = json.loads(files[-1].read_text(encoding="utf8")) if files else None
            snap = advance(prev, days, bars, weights, nxt)
            file.write_text(json.dumps(snap,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")
        if switch:
            record_switch(folder, days, bars, weights[-1], nxt)
        for window in windows:
            first = days.index(window["dates"][0])
            if days[first:] != window["dates"]:
                raise ValueError("Comparison dates differ")
            window["curves"][name] = np.round(replay(days,bars,weights,first),2).tolist()
    if history["cutoff"] == day:
        history.setdefault("holds", {day: {}})
        path.write_text(json.dumps(history, separators=(",",":"),allow_nan=False),encoding="utf8")
