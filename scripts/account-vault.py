"""Encrypt internal state; publish only the public paper-account view."""
import argparse
import json
import os
from pathlib import Path

from app.services.encrypted_data import decrypt, encrypt

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("unlock", "lock", "site"))
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
folder = root / "account"
folder.mkdir(exist_ok=True)
password = os.environ.get("DESK_PASSWORD", "")
vault = folder / "state.enc.json"
if args.mode == "unlock":
    data = decrypt(json.loads(vault.read_text()), password)
    for name, value in data.items():
        if name not in ("config", "shadow"):
            raise ValueError("Unexpected account entry")
        (folder / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
elif args.mode == "lock":
    data = {p.stem: json.loads(p.read_text(encoding="utf8")) for p in (folder/"config.json", folder/"shadow.json") if p.exists()}
    from app.services.history_compare import refresh as refresh_history
    from app.services import h4982, paired_desk
    refresh = paired_desk.read(root/"research/output/forward_data/daily_update.json")
    if refresh["status"] != "ok":
        raise ValueError("Market data incomplete")
    day = refresh["data_date"]
    refresh_history(root, day)
    h4982.record(root/"research/output/forward_data", day, paired_desk.sessions(day)[0], paired_desk.CAL)
    vault.write_text(json.dumps(encrypt(data, password)), encoding="utf8")
else:
    public = root / "frontend/public/data"
    public.mkdir(parents=True, exist_ok=True)
    from app.services.paired_desk import publish, read, sessions
    refresh = root / "research/output/forward_data/daily_update.json"
    status = read(refresh)
    day = status["data_date"]
    publish(root, dict(data_date=day, next_open_plan=dict(next_open_date=sessions(day)[0])
                       if status["status"] == "ok" else None))
    history = refresh.parent/"history_compare_v1.json"
    (public/"history-compare.json").write_bytes(history.read_bytes() if history.exists() else b'{}')
    (public/"account.json").write_bytes((public/"x125-report.json").read_bytes())
    (public/"desk.enc.json").unlink(missing_ok=True)
print(f"Account data {args.mode} completed; credentials omitted")
