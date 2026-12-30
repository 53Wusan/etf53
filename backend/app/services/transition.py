"""A separate paper path for investors starting with the last A5 holdings."""
import json
import math
from copy import deepcopy
from datetime import date

from app.services import h4982 as engine, paired_desk as desk


def inherit(snapshot, bars):
    old = deepcopy(snapshot["books"]["A5"])
    source = snapshot["views"]["A5"]
    book = engine.start()
    book["cash"] = source["cash"]
    for row in source["rows"]:
        s = row["symbol"]
        if s in bars:
            # A5 units are adjusted. Carry value and cost at the cutover close.
            book["positions"][s] = dict(quantity=row["value"]/bars[s]["close"], cost=row["cost"])
            old["core"].pop(s, None)
    old.update(cash=0., actions=[], moving=False, flat={},
               trend=[dict(cash=0., qty=0., cost=0.) for _ in range(4)])
    return old, book


def switch_plan(old, book, prices, bars, signal, day):
    # Run the exact A5 exit state machine on remaining lots, without new entries.
    old["actions"], rows = desk.core_exits(old["core"], prices, day)
    for row in rows:
        p = old["core"][row["symbol"]]
        age = (date.fromisoformat(day)-date.fromisoformat(p["first"])).days
        row.update(daysLeft=max(0, 150-age), drop=max(0., 1-prices[row["symbol"]][1]/p["peak"]))
    view = engine.plan(book, bars, signal, sum(r["value"] for r in rows))
    view.update(legacy=rows, gap=False, skipped=[], actions=old["actions"]+view["actions"])
    return view


def record_switch(folder, days, bars, signal, nxt):
    dest = folder/"switch_v1"
    dest.mkdir(exist_ok=True)
    day = days[-1]
    path = dest/f"{day}.json"
    if path.exists():
        return
    files = sorted(dest.glob("*.json"))
    prev = desk.read(files[-1]) if files else None
    fills, skipped = [], []
    if prev:
        old, book = prev["old"], prev["book"]
        first = days.index(prev["next"])
        if not first or days[first-1] != prev["day"]:
            raise ValueError("Transition calendar mismatch")
        for s in bars[-1]:
            split = math.prod(b[s]["split_factor"] for b in bars[first:])
            if not math.isclose(prev["view"]["closes"][s], bars[first-1][s]["close"]*split, abs_tol=.01):
                raise ValueError("Transition close mismatch: "+s)
        for i in range(first, len(days)):
            pending = book["actions"]
            traded = engine.execute(book, bars[i], days[i])
            fills.extend(traded)
            skipped.extend(a["symbol"] for a in pending if not any(t["symbol"] == a["symbol"] for t in traded))
            if i == first:
                sold = desk.execute(old, desk.load_prices(folder/day, day, days[i]), days[i])
                fills.extend({k:v for k,v in t.items() if k != "quantity"} for t in sold)
                book["cash"] += old["cash"]
                old.update(cash=0., actions=[])
    else:
        snapshot = desk.read(folder/"paired_v1"/path.name)
        old, book = inherit(snapshot, bars[-1])
    view = switch_plan(old, book, desk.load_prices(folder/day, day, day), bars[-1], signal, day)
    if not prev and not math.isclose(view["nav"], snapshot["views"]["A5"]["nav"], abs_tol=.01):
        raise ValueError("Transition value mismatch")
    view.update(since=prev["view"]["since"] if prev else day, fills=fills, skipped=skipped,
                gap=bool(prev and prev["next"] != day))
    snap = dict(day=day, next=nxt, view=view, old=old, book=book)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def allocation(view, active=True):
    """Close-marked estimates, using one fixed NAV for the entire order list."""
    nav = view["nav"]
    values = {r["symbol"]: r["value"] for r in view["rows"]+view["legacy"]}
    held = sum(values.values())
    if not nav > 0 or not math.isclose(held+view["cash"]+view.get("receivable",0.), nav, abs_tol=.01):
        raise ValueError("Invalid transition balance")
    result = dict(held=held/nav, cash=view["cash"]/nav, weights={s:x/nav for s,x in values.items()})
    if not active:
        return result
    buy = sell = fees = 0.
    for a in view["actions"]:
        s, amount = a["symbol"], a["amount"]
        if amount <= 0 or a["side"] not in ("buy","sell"):
            raise ValueError("Invalid action")
        before = values.get(s, 0.)
        if a["side"] == "buy":
            buy += amount
            fees += amount*((1+engine.SLIP)*(1+engine.FEE)-1)
            values[s] = before+amount
        else:
            sell += amount
            fees += amount*(1-(1-engine.FEE)*(1-engine.SLIP if "quantity" in a else 1))
            values[s] = before-amount
        a.update(weight=amount/nav, before=before/nav)
    after = nav-fees
    cash = view["cash"]-buy+sell-fees
    if cash < -.01 or any(x < -.01 for x in values.values()):
        raise ValueError("Unfunded transition")
    for a in view["actions"]:
        a["after"] = max(0., values[a["symbol"]])/after
    result.update(buy=buy/nav, sell=sell/nav, invested=sum(values.values())/after,
                  available=cash/after, projected={s:max(0.,x)/after for s,x in values.items()})
    return result


def reminder(view):
    p = view.get("allocation") or allocation(view)
    lines = [f'X125 · 买入 {p["buy"]:.2%} · 卖出 {p["sell"]:.2%}（占 ETF 账户净值）',
             f'总持仓 {p["held"]:.2%} → {p["invested"]:.2%} · 现金 {p["cash"]:.2%} → {p["available"]:.2%}',
             '含旧仓，按收盘价估算全部成交并计费，跳空或跳过会改变结果。请核对实际持仓及挂单。']
    if view.get("receivable"):
        lines.append(f'另有应收分红 ${view["receivable"]:,.2f}')
    if view["gap"]:
        lines.append("期间行情有缺口，请先核对成交。")
    if view["skipped"]:
        lines.append("上次开盘超限跳过 " + "、".join(view["skipped"]))
    if not view["actions"]:
        lines.append("换仓账户本次无买卖。")
    for a in view["actions"]:
        side = "拟买入" if a["side"] == "buy" else "拟卖出"
        units = f'{a["quantity"]:.4f}'.rstrip('0').rstrip('.')+" 股" if "quantity" in a else "最早一笔"
        cap = f' · 开盘高于 ${a["limit"]:.4f} 跳过' if "limit" in a else ""
        lines.append(f'{a["symbol"]} {side} {units} · 占净值 {a["weight"]:.2%} · 仓位 {a["before"]:.2%} → {a["after"]:.2%} · 约 ${a["amount"]:,.2f}{cap} · {a["reason"]}')
    for r in view["rows"]:
        if not any(a["symbol"] == r["symbol"] for a in view["actions"]):
            lines.append(f'{r["symbol"]} 保留 · 已有 {r["value"]/view["nav"]:.2%} · 目标 {view["signal"][r["symbol"]]:.1%}')
    if view["legacy"]:
        lines.append("旧仓只卖不买，卖款下次计划可用。")
        for r in view["legacy"]:
            if any(a["symbol"] == r["symbol"] for a in view["actions"]):
                continue
            state = f'已保护，回落 {r["drop"]:.1%} / 10%' if r["armed"] else "未启动保护"
            lines.append(f'{r["symbol"]} 继续持有 {r["lots"]} 笔 · 仓位 {r["value"]/view["nav"]:.2%} · {state} · 距到期 {r["daysLeft"]} 天')
    else:
        lines.append("旧标的已退出，继续按承接账户的实际余额模拟。")
    return "\n".join(lines)
