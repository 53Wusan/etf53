"""Forward paper books. Snapshot once per validated US close, never revise an order."""
import json
import math
from datetime import date, timedelta
from copy import deepcopy

import pandas as pd
import pandas_market_calendars as mcal

from app.services.market_brief import YahooChartProvider, PublicHistoryProvider, price_metrics

START = "2026-12-23"
CORE = "TQQQ FAS GDXU CURE TECL UPRO EDC UGL".split()
PRIMARY = "X125"
RULES = {"K35": (100, .60, .35), "A5": (125, .70, .45)}
CAL = mcal.get_calendar("NYSE")


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def seed(account):
    if account["data_date"] != START or account["next_open_plan"]["actions"]:
        raise ValueError("Invalid cutover")
    positions, flat = {}, {}
    for t in account["trades"]:
        s = t["symbol"]
        if not t["position_lots"]:
            flat[s] = t["date"]
    for s, p in account["positions"].items():
        buys = [t for t in account["trades"] if t["symbol"] == s and t["side"] == "buy"]
        lots = [[t["quantity"], (t["gross_hkd"]+t["fee_hkd"])/7.8] for t in buys[-p["lots"]:]]
        if (s not in CORE or len(lots) != p["lots"]
                or not math.isclose(sum(q for q, _ in lots), p["quantity"])
                or not math.isclose(sum(k for _, k in lots), p["cost_hkd"]/7.8)):
            raise ValueError("FIFO mismatch")
        positions[s] = dict(lots=lots, first=p["first_buy_date"], last=p["last_buy_date"],
                            price=p["last_buy_price"], peak=p["peak_price"], armed=p["exit_armed"],
                            selling=p["selling"], sold=p["last_sell_date"])
    return dict(core=positions, flat=flat, cash=account["cash_usd"], moving=True,
                trend=[dict(cash=0., qty=0., cost=0.) for _ in range(4)], actions=[])


def sessions(day):
    d = date.fromisoformat(day)
    schedule = CAL.schedule(d.replace(day=1), d+timedelta(days=35))
    if pd.Timestamp(day) not in schedule.index:
        raise ValueError("Not a session")
    future = schedule.loc[schedule.index > pd.Timestamp(day)]
    nxt = future.index[0]
    slot = sum(x.month == nxt.month and x <= nxt for x in schedule.index)
    return str(nxt.date()), future.iloc[0].market_open.isoformat(), slot


def load_prices(folder, day, since):
    needed = CAL.valid_days(pd.Timestamp(day)-pd.Timedelta(days=50), day).tz_localize(None)[-21:]
    prices = {}
    for s in CORE + ["SOXL"]:
        f = pd.read_csv(folder/f"{s}_inputs.csv", index_col="date", parse_dates=True)
        c = f.close.tail(21)
        if not c.index.equals(needed) or not all(math.isfinite(x) and x > 0 for x in c):
            raise ValueError(s+" incomplete")
        op = float(f.loc[since, "open"])
        score = float(f.without_long.iloc[-1])
        if not math.isfinite(score) or not math.isfinite(op) or op <= 0:
            raise ValueError(s+" invalid")
        prices[s] = (op, float(c.iloc[-1]), score, float(c.pct_change().std()*math.sqrt(252)))
    return prices


def proxy(day):
    d = date.fromisoformat(day)
    for provider in (YahooChartProvider(), PublicHistoryProvider()):
        try:
            f = provider.history("SOXX", d-timedelta(days=800), d)
            f.index = pd.to_datetime(f.index)
            if price_metrics(f, "SOXX", d)["fresh"]:
                return f.adjusted_close.loc[:day]
        except Exception:
            continue
    raise ValueError("SOXX history unavailable")


def execute(b, prices, day):
    fills = []
    for a in b["actions"]:
        s = a["symbol"]
        op = prices[s][0]
        if s == "SOXL":
            sleeve = b["trend"][a["slot"]]
            qty = a.get("delta")
            if qty is None:
                qty = min(a["weight"]*(sleeve["cash"]/op+sleeve["qty"])-sleeve["qty"], a["room"]/op)
                # No reversal after an opening gap.
                if (qty > 0) != (a["side"] == "buy"):
                    continue
            qty = min(qty, sleeve["cash"]/op/1.001)
            if abs(qty*op) < 1e-7:
                continue
            cost = qty*op*(1.001 if qty > 0 else .999)
            sleeve["cost"] += cost if qty > 0 else sleeve["cost"]*qty/sleeve["qty"]
            sleeve["qty"] += qty
            sleeve["cash"] -= cost
        elif a["side"] == "buy":
            cost = a["amount"]
            qty = cost/op/1.001
            p = b["core"].setdefault(s, dict(first=day, peak=op, armed=False, selling=False, sold=None, lots=[]))
            p.update(last=day, price=op)
            p["lots"].append([qty, cost])
            b["cash"] -= cost
        else:
            p = b["core"][s]
            units, _ = p["lots"].pop(0)
            qty = -units
            b["cash"] += units*op*.999
            p.update(sold=day, selling=True)
            if not p["lots"]:
                del b["core"][s]
                b["flat"][s] = day
        fills.append(dict(date=day, symbol=s, side=a["side"], amount=abs(qty)*op,
                          quantity=abs(qty), price=op, reason=a["reason"]))
    return fills


def core_exits(core, prices, day):
    actions, rows = [], []
    def age(start):
        return (date.fromisoformat(day)-date.fromisoformat(start)).days
    for s, p in core.items():
        _, c, score, _ = prices[s]
        value = c*sum(q for q, _ in p["lots"])
        cost = sum(k for _, k in p["lots"])
        p["peak"] = max(p["peak"], c)
        p["armed"] = p["armed"] or score >= 20 or value >= 1.5*cost
        expired = age(p["first"]) >= 150
        if expired or (p["armed"] and c <= .9*p["peak"] and (not p["sold"] or age(p["sold"]) >= 1)):
            actions.append(dict(symbol=s, side="sell", amount=p["lots"][0][0]*c,
                                reason="持有满 150 天，卖最早一笔" if expired else "保护已启动，从高点回落 10%，卖最早一笔"))
        rows.append(dict(symbol=s, lots=len(p["lots"]), value=value, cost=cost, score=score,
                         first=p["first"], armed=p["armed"], selling=p["selling"]))
    return actions, rows


def plan(name, book, prices, day, slot, series):
    ma, target, cap = RULES[name]
    core, trend = book["core"], book["trend"]
    actions, rows = core_exits(core, prices, day)
    def age(start):
        return (date.fromisoformat(day)-date.fromisoformat(start)).days
    price = prices["SOXL"][1]
    soxl = sum(t["qty"] for t in trend)*price
    base = sum(r["value"] for r in rows)+book["cash"]
    nav = base+soxl+sum(t["cash"] for t in trend)
    if book["moving"]:
        transfer = min(book["cash"], max(0., base-nav/2))
        book["cash"] -= transfer
        base -= transfer
        for t in trend:
            t["cash"] += transfer/4
        book["moving"] = base > nav/2+.000001
    available, count = book["cash"], len(core)
    for s in sorted(CORE, key=lambda x: (prices[x][2], x)):
        _, c, score, vol = prices[s]
        p = core.get(s)
        if p:
            if (p["selling"] or len(p["lots"]) >= 4 or score > 0 or age(p["last"]) < 3
                    or c > .95*p["price"] or any(a["symbol"] == s for a in actions)):
                continue
        elif score > 10 or count >= 5 or age(book["flat"].get(s, "2000-01-01")) < 7:
            continue
        budget = base*.09*min(1., .4/max(.01, vol))
        if budget <= available:
            available -= budget
            count += int(not p)
            actions.append(dict(symbol=s, side="buy", amount=budget,
                                reason="评分 ≤ 0，距上笔下跌至少 5%" if p else "评分 ≤ 10，首次分批"))
    if soxl > 1e-7:
        rows.append(dict(symbol="SOXL", lots=sum(t["qty"] > 1e-9 for t in trend), value=soxl,
                         cost=sum(t["cost"] for t in trend)))
    signal = None
    if series is not None:
        avg = float(series.tail(ma).mean())
        last = float(series.iloc[-1])
        signal = dict(avg=avg, last=last, on=last > avg)
        for j, t in enumerate(trend):
            a = dict(symbol="SOXL", slot=j)
            if soxl > nav*cap+1e-7:
                delta = t["qty"]*(.9*cap*nav/soxl-1)
                a.update(delta=delta, reason=f"超过 {cap:.0%} 触发线，第 {j+1} 份减仓")
            elif slot == 1+5*j and t["cash"]+t["qty"]*price > 0:
                w = min(1., target/max(.01, prices["SOXL"][3])) if signal["on"] else 0.
                actual = t["qty"]*price/(t["cash"]+t["qty"]*price)
                if w*actual > 0 and abs(w-actual) < .05:
                    continue
                room = max(0., cap*nav-soxl)
                delta = min(w*(t["cash"]/price+t["qty"])-t["qty"], room/price)
                a.update(weight=w, room=room, reason=f"第 {j+1} 份按开盘价调至本份 {w:.1%}")
            else:
                continue
            if abs(delta*price) > 1e-7:
                actions.append(dict(**a, side="buy" if delta > 0 else "sell", amount=abs(delta)*price))
    if min(book["cash"], *(min(t["cash"], t["qty"]) for t in trend)) < -1e-6:
        raise ValueError("Negative balance")
    book["actions"] = actions if series is not None else []
    return dict(nav=nav, cash=book["cash"]+sum(t["cash"] for t in trend), rows=rows,
                allocation=(nav-base)/nav, moving=book["moving"], signal=signal, actions=book["actions"])


def snapshot(folder, account, prev=None, series=None):
    day = account["data_date"]
    nxt, opening, slot = sessions(day)
    if account["next_open_plan"]["next_open_date"] != nxt:
        raise ValueError("Account calendar mismatch")
    fill_day = prev["next"] if prev else day
    if fill_day > day or (prev and series is None):
        raise ValueError("Missing session")
    prices = load_prices(folder/day, day, fill_day)
    books, views = {}, {}
    for name in RULES:
        b = deepcopy(prev["books"][name]) if prev else seed(account)
        fills = execute(b, prices, fill_day)
        v = plan(name, b, prices, day, slot, series)
        if not prev and not math.isclose(v["nav"], account["equity_usd"]):
            raise ValueError("Seed NAV mismatch")
        v["fills"] = fills
        books[name], views[name] = b, v
    views["legacy"] = dict(nav=account["equity_usd"], cash=account["cash_usd"],
                           rows=[dict(symbol=s, value=p["market_value_hkd"]/7.8,
                                      cost=p["cost_hkd"]/7.8, lots=p["lots"], first=p["first_buy_date"],
                                      armed=p["exit_armed"], selling=p["selling"])
                                 for s, p in account["positions"].items()],
                           actions=[dict(symbol=a["symbol"], side=a["side"], reason=a["reason"])
                                    for a in account["next_open_plan"]["actions"]],
                           fills=[])
    obs = read(folder/"account_observation/rank2-account-observation-v1"/f"{day}.json")["payload"]
    if not math.isclose(obs["equity_usd"], account["equity_usd"]):
        raise ValueError("Control mismatch")
    return dict(day=day, next=nxt, opening=opening, slot=slot, books=books, views=views,
                gap=day != fill_day, benchmark=obs["benchmark_usd"])


def record(root, account):
    folder = root/"research/output/forward_data"
    dest = folder/"paired_v1"
    day = account["data_date"]
    path = dest/f"{day}.json"
    if path.exists():
        return
    prev = read(sorted(dest.glob("*.json"))[-1])
    data = snapshot(folder, account, prev, proxy(day))
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf8")


def publish(root, account):
    public = root/"frontend/public/data"
    folder = root/"research/output/forward_data/paired_v1"
    records = [read(file) for file in sorted(folder.glob("*.json"))]
    current = records[-1]
    catalog = read(public/"catalog-rank2.json")
    ok = (current["day"] == account["data_date"] == catalog["cutoff"]
          and not catalog["stale"] and account.get("next_open_plan") is not None
          and pd.Timestamp(current["opening"]) == pd.Timestamp(catalog["open_at"]))
    history = []
    trades = {name: [] for name in RULES}
    for rec in records:
        history.append(dict(day=rec["day"], benchmark=rec["benchmark"], gap=rec["gap"],
                            **{k: v["nav"] for k, v in rec["views"].items()}))
        for name in trades:
            trades[name].extend(rec["views"][name]["fills"])
    legacy = [dict(date=t["date"], symbol=t["symbol"], side=t["side"], amount=t["gross_hkd"]/7.8,
                   reason=t["reason"]) for t in account["trades"]]
    prior = [t for t in legacy if t["date"] <= START]
    for name in RULES:
        trades[name] = prior+trades[name]
    trades["legacy"] = legacy
    data = {k: v for k, v in current.items() if k != "books"}
    for name in RULES:
        book = current["books"][name]
        for row in data["views"][name]["rows"]:
            s = row["symbol"]
            if s in book["core"] and row["first"] <= START:
                p = book["core"][s]
                age = (date.fromisoformat(current["day"])-date.fromisoformat(p["first"])).days
                close = row["value"]/sum(q for q, _ in p["lots"])
                row.update(inherited=True, daysLeft=max(0, 150-age), drop=max(0., 1-close/p["peak"]))
    from app.services.h4982 import MODELS
    from app.services.transition import reminder
    for name in (*MODELS, "switch"):
        series = [read(f) for f in sorted((folder.parent/(name.lower()+"_v1")).glob("*.json"))]
        if series:
            latest = series[-1]
            if (latest["day"], latest["next"]) != (current["day"], current["next"]):
                raise ValueError(name+" book is out of sync")
            data["views"][name] = latest["view"]
        elif ok:
            raise ValueError("Missing book: "+name)
        else:
            data["views"][name] = dict(nav=0, cash=0, rows=[], actions=[], fills=[], unavailable=True)
        trades[name] = [t for rec in series for t in rec["view"]["fills"]]
        by_day = {r["day"]: r["view"]["nav"] for r in series}
        for row in history:
            row[name] = by_day.get(row["day"])
        if name == PRIMARY:
            h_records = series
    main = data["views"][PRIMARY]
    comparison = read(folder.parent/"history_compare_v1.json")
    holds = comparison.get("holds", {})
    for row in history:
        if row["day"] in holds:
            values = holds[row["day"]]
            for name in ("B3", "B4"):
                row[name] = sum(values[name].values()) if values else comparison["initial"]
    data["holds"] = holds.get(current["day"])
    data["reminder"] = reminder(data["views"]["switch"]) if ok else ""
    data.update(ok=bool(ok), history=history, trades=trades)
    if not ok:
        for v in data["views"].values():
            v["actions"] = []
    data["primary"] = PRIMARY
    positions = {r["symbol"]: dict(quantity=r["quantity"], lots=1, profit_pct=100*(r["value"]/r["cost"]-1))
                 for r in main["rows"]}
    fills = [dict(t, signal_date=h_records[-2]["day"]) for t in main["fills"]] if len(h_records)>1 else []
    report = dict(primary=PRIMARY, reminder=data["reminder"], data_date=current["day"], initial_usd=45000, equity_usd=main["nav"],
                  cash_usd=main["cash"], receivable_usd=main.get("receivable", 0),
                  positions=positions, trades=fills, opening=current["opening"],
                  next_open_plan=dict(signal_date=current["day"], next_open_date=current["next"],
                                      actions=main["actions"]) if ok else None)
    (public/"x125-report.json").write_text(json.dumps(report if not main.get("unavailable") else {}, allow_nan=False), encoding="utf8")
    (public/"paired.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf8")
