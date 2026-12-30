"""Persist a receipt only after the Pages deployment has succeeded."""
import argparse

from app.services.account_observation import record_publication

parser = argparse.ArgumentParser()
parser.add_argument("day")
args = parser.parse_args()
from pathlib import Path
from datetime import datetime, timezone
import json

folder = Path(__file__).resolve().parents[1]/"research/output/forward_data"
if (folder/"switch_v1").is_dir():
    source = folder/"switch_v1"/f"{args.day}.json"
    if not source.exists():
        raise ValueError("Missing X125 observation")
    dest = folder/"account_observation"/"x125"/source.name
    dest.parent.mkdir(exist_ok=True, parents=True)
    if not dest.exists():
        dest.write_text(json.dumps(dict(day=args.day, published_at=datetime.now(timezone.utc).isoformat())), encoding="utf8")
else:
    record_publication(args.day)
print("Publication receipt saved without rewriting daily observations")
