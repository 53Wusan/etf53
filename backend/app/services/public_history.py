"""Read public Stock Analysis history without executing third-party page code."""

from __future__ import annotations

import json
import math
import re
from datetime import date
from urllib.parse import quote

import httpx
import pandas as pd

from app.services.market_data import MarketDataError, _clean_frame


class PublicHistoryProvider:
    name = "stockanalysis-spglobal"
    # Read the page's numeric history records only. Never evaluate its JavaScript.
    record = re.compile(
        r"\{a:([^,{}]+),c:([^,{}]+),h:([^,{}]+),l:([^,{}]+),o:([^,{}]+),"
        r't:"(\d{4}-\d{2}-\d{2})",v:([^,{}]+),ch:[^{}]+\}'
    )

    def history(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        url = f"https://stockanalysis.com/etf/{quote(symbol.lower(), safe='')}/history/"
        try:
            response = httpx.get(url, timeout=25, follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MarketDataError(f"公开行情页无法获取 {symbol}: {exc}") from exc
        html = response.text
        if self.column_marker in html:
            info = re.search(r'data:\{info:\{type:"etf",[^{}]*?symbol:"([^"]+)",ticker:"([^"]+)"', html)
            history = re.search(r'topic:"history",ticker:"([^"]+)"', html)
            identities = (*info.groups(), history[1]) if info and history else ()
        else:
            identity = re.search(r'data:\{id:\d+,symbol:"([^"]+)",source:"[^"]+"', html)
            identities = identity.groups() if identity else ()
        if not identities or any(value.upper() != symbol.upper() for value in identities):
            raise MarketDataError(f"公开行情页的品种身份与 {symbol} 不符")
        frame = self.parse(html, start, end)
        frame.attrs["source_url"] = url
        frame.attrs["provider"] = self.name
        return frame

    column_marker = "data:{data:{cols:"

    @classmethod
    def _records(cls, html: str):
        if cls.column_marker not in html:
            return cls.record.findall(html)
        if html.count(cls.column_marker) != 1:
            raise MarketDataError("公开行情页包含多个历史数据表")
        decoder = json.JSONDecoder()
        try:
            names, pos = decoder.raw_decode(html, html.index(cls.column_marker) + len(cls.column_marker))
            if not html.startswith(",v:", pos):
                raise ValueError
            arrays, pos = decoder.raw_decode(html, pos + 3)
            if not isinstance(names, list) or not isinstance(arrays, list):
                raise ValueError
            columns = dict(zip(names, arrays, strict=True))
            if len(columns) != len(names) or not all(isinstance(v, list) for v in arrays):
                raise ValueError
            if len({len(v) for v in arrays}) != 1:
                raise ValueError
            # The provider explicitly flags histories where adjusted and raw closes coincide.
            if "a" not in columns and re.match(r",aSameAsC:1[,}]", html[pos:]):
                columns["a"] = columns["c"]
            rows = list(zip(*(columns[key] for key in "achlotv"), strict=True))
            for row in rows:
                if not isinstance(row[5], str) or not all(
                    type(v) in (int, float) and math.isfinite(v) for v in (*row[:5], row[6])
                ):
                    raise ValueError
            return rows
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            raise MarketDataError("公开行情页历史数据列无效或不完整") from exc

    @classmethod
    def parse(cls, html: str, start: date, end: date) -> pd.DataFrame:
        rows = []
        for adjusted, close, high, low, opening, day, volume in cls._records(html):
            try:
                stamp = date.fromisoformat(day)
                if start <= stamp <= end:
                    rows.append(
                        {
                            "date": stamp,
                            "open": float(opening),
                            "high": float(high),
                            "low": float(low),
                            "close": float(close),
                            "adjusted_close": float(adjusted),
                            "volume": float(volume),
                            "split_factor": 1.0,
                        }
                    )
            except ValueError as exc:
                raise MarketDataError("公开行情页包含无效数字") from exc
        if not rows:
            raise MarketDataError("公开行情页没有所需区间的完整日线，不会使用页面现价替代")
        frame = pd.DataFrame(rows).set_index("date")
        if frame.index.has_duplicates:
            raise MarketDataError("公开行情页包含重复日期")
        return _clean_frame(frame)
