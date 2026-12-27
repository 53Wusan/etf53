import json
import pandas as pd
import pytest
from app.services import h4982 as h, feishu_digest
from app.services.execution_data_refresh import _published_units


def bars(price=100):
    return {s: dict(close=price, open=price, split_factor=1, dividend=0.) for s in h.SYMBOLS}


def test_thresholds_and_recovery():
    soxx = pd.Series(range(100,400),dtype=float)
    qqq = pd.Series([100.]*300)
    qqq.iloc[-5:] = [82.5,85,85.1,83,80]
    w = h.signals(soxx,qqq,qqq*0+20)
    assert w.ramp.tail().tolist() == [0,0,1,2,0]
    assert w.USD.iloc[-6] == pytest.approx(.75)
    assert w.TQQQ.iloc[-6] == pytest.approx(.10)
    assert w.UGL.iloc[-1] == pytest.approx(.11)
    assert w.USD.iloc[-3] == pytest.approx(.075)


def test_funded_whole_orders_and_gap():
    book = h.start()
    w = dict(USD=.75,TQQQ=.10,UGL=.11)
    view = h.plan(book,bars(),w)
    assert sum(a["limit"]*a["quantity"]*1.001**2 for a in view["actions"]) <= h.CAPITAL
    today = bars()
    today["USD"]["open"] = 106.01
    fills = h.execute(book,today,"open")
    assert [a["symbol"] for a in fills] == ["TQQQ","UGL"]
    assert h.plan(book,today,dict(USD=.049,TQQQ=.11,UGL=.11))["actions"] == []
    book["cash"] = 0.
    actions = h.plan(book,bars(),dict(USD=.75,TQQQ=0.,UGL=0.))["actions"]
    assert all(a["side"] == "sell" for a in actions) and len(actions)==2


def test_split_and_distribution():
    b = h.start()
    b["positions"]["USD"] = dict(quantity=10,cost=1000.)
    today = bars(50)
    today["USD"].update(split_factor=2,dividend=1.)
    h.execute(b,today,"ex")
    assert b["positions"]["USD"]["quantity"] == 20
    for _ in range(4):
        h.execute(b,bars(),"next")
    assert b["cash"] == h.CAPITAL
    h.execute(b,bars(),"fifth")
    assert b["cash"] == h.CAPITAL+20


def test_reviewed_dividend_only():
    f = pd.DataFrame(dict(close=[52.08,53.72,54.49], adjusted_close=[51.885,53.72,54.49],
                          split_factor=1.),index=pd.date_range("2026-12-22",periods=3))
    result = _published_units("TQQQ",f)
    assert result.adjusted_close.iloc[-1]/result.adjusted_close.iloc[-2] == pytest.approx(54.49/53.72)
    assert result.adjusted_close.iloc[-2]/result.adjusted_close.iloc[0] == pytest.approx(53.72/52.08)
    f.iloc[0,1] = 51.95
    with pytest.raises(ValueError):
        _published_units("TQQQ",f)


def test_release_does_not_send(tmp_path,monkeypatch):
    event = tmp_path/"event.json"
    event.write_text(json.dumps(dict(head_commit=dict(message="release [site-only]"))))
    monkeypatch.setenv("GITHUB_EVENT_NAME","push")
    monkeypatch.setenv("GITHUB_EVENT_PATH",str(event))
    assert "仅发布网站" in feishu_digest.run(tmp_path)
    monkeypatch.setenv("GITHUB_EVENT_NAME","schedule")
    monkeypatch.delenv("FEISHU_WEBHOOK_URL",raising=False)
    assert "配置" in feishu_digest.run(tmp_path)


def test_published_legacy_definition_unchanged():
    from app.services import account_observation as obs
    from pathlib import Path
    import hashlib
    directory = obs._directory()
    old = json.loads((directory/"kickoff.json").read_text(encoding="utf8"))["definition"]
    services = Path(obs.__file__).parent
    hashes = {name: hashlib.sha256((services/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for name in old["code_sha256"]}
    candidate = {**old, "code_sha256": hashes}
    assert obs._chain_definition(directory,candidate) == old
    assert obs._chain_definition(directory,dict(candidate,initial_usd=1)) != old
