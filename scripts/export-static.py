"""Export market/research views only: no credentials, account config or real trades."""
import json
from pathlib import Path

import pandas as pd
import pandas_market_calendars as mcal
from app.services.account_observation import status as account_observation
from app.services.execution_research import dashboard, history_view
from app.services.market_brief import status as market_brief
from app.services.research_cockpit import INPUT_SYMBOLS
from app.services.strategy_desk import (
    curated_strategies,
    observation_summary,
    strategy_detail,
)

root = Path(__file__).resolve().parents[1] / "frontend/public/data"


def save(path, value):
    destination = root / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf8")


partial_path = root.parents[2] / "research/output/forward_data/daily_partial.json"
partial = json.loads(partial_path.read_text(encoding="utf8")) if partial_path.exists() else None
partial_items = partial["items"] if partial else {}

if partial:
    print("Incomplete desk:", partial["target_date"], sorted(partial["failed_symbols"]))
    for symbol, sources in partial["failed_symbols"].items():
        if isinstance(sources, dict):
            for provider, message in sources.items():
                print(symbol, provider, str(message).split("http")[0][:180])

for profile in ("rank2", "short"):
    catalog = dashboard(profile)
    last = pd.Timestamp(catalog["cutoff"])
    schedule = mcal.get_calendar("NYSE").schedule(start_date=last+pd.Timedelta(days=1), end_date=last+pd.Timedelta(days=14))
    catalog["valid_until"] = (schedule.iloc[0].market_close+pd.Timedelta(minutes=30)).isoformat()
    catalog["open_at"] = schedule.iloc[0].market_open.isoformat()
    if partial:
        catalog.update(stale=True, next_open_plan=None,
                       last_completed_session=partial["target_date"],
                       partial_update={"target_date": partial["target_date"],
                                       "failed_symbols": sorted(partial["failed_symbols"])})
        for item in catalog["items"]:
            updated = partial_items.get(item["symbol"])
            if updated:
                item.update({key: value for key, value in updated.items() if key != "history"})
                item.update(phase="部分更新", action="暂停", reason="组合计划待完整行情")
    save(f"catalog-{profile}.json", catalog)
for symbol in INPUT_SYMBOLS:
    history = partial_items[symbol]["history"] if symbol in partial_items else history_view(symbol, 0)
    save(f"history-{symbol}.json", history)
    save(f"observation-{symbol}.json", observation_summary(symbol))
cards = curated_strategies()
save("strategies.json", cards)
for item in cards["items"]:
    save(f"strategy-{item['id']}.json", strategy_detail(item["id"]))
save("account-observation.json", account_observation())
save("market-brief.json", market_brief())
print("Static market/research views exported; private account omitted")

# Research unavailability must never take down a validated paper account.
try:
    from app.services.strategy_trials import export_trials
    save("trials.json", export_trials())
    print("Independent A/B/C/D curves verified and exported")
except Exception as exc:
    print("::warning::Trial comparison unavailable", type(exc).__name__)
    save("trials.json", {"unavailable": True})
