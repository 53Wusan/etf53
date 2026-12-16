from datetime import date

import httpx
import pytest

from app.services.market_data import MarketDataError
from app.services.public_history import PublicHistoryProvider

DAY = date(2026, 12, 15)
PAGE = (
    'data:{info:{type:"etf",subtype:"etf",symbol:"tqqq",ticker:"TQQQ"}},'
    'data:{data:{cols:["t","o","h","l","c","v"],'
    'v:[["2026-12-15"],[45],[46],[42],[43],[101]],aSameAsC:1,lastCh:1},'
    'trust:{topic:"history",ticker:"TQQQ"}}'
)


def fetch(monkeypatch, html):
    def get(url, **kwargs):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    return PublicHistoryProvider().history("TQQQ", DAY, DAY)


@pytest.mark.parametrize(
    "html,adjusted",
    [
        (PAGE, 43),
        (PAGE.replace('"v"]', '"v","a"]').replace('[101]],aSameAsC:1', '[101],[42.5]]'), 42.5),
        ('data:{id:1,symbol:"TQQQ",source:"spg",rows:[{a:42,c:43,h:46,l:42,o:45,t:"2026-12-15",v:101,ch:1}]}', 42),
    ],
)
def test_public_history_formats(monkeypatch, html, adjusted):
    frame = fetch(monkeypatch, html)
    assert list(frame.index) == [DAY]
    assert frame.loc[DAY, ["open", "high", "low", "close", "adjusted_close", "volume"]].tolist() == [
        45, 46, 42, 43, adjusted, 101
    ]


@pytest.mark.parametrize(
    "html",
    [
        PAGE.replace("tqqq", "soxl"),
        PAGE.replace('history",ticker:"TQQQ"', 'history",ticker:"SOXL"'),
        PAGE.replace("aSameAsC:1", "aSameAsC:0"),
        PAGE.replace("[45]", "[45,44]"),
        PAGE.replace("[46]", "[null]"),
        PAGE.replace('"v"]', '"c"]'),
        PAGE.replace("2026-12-15", "2026-12-14"),
        PAGE + PAGE,
    ],
)
def test_reject_ambiguous_or_incomplete_history(monkeypatch, html):
    with pytest.raises(MarketDataError):
        fetch(monkeypatch, html)
