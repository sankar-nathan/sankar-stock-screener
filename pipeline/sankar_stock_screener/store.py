"""Persistent store (a folder of Parquet/JSON files kept on the repo's `data` branch).

Keeping raw data between runs means one bad day at a data source never empties
the website: we always fall back to the last good copy.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- generic
    def _p(self, name: str) -> Path:
        return self.root / name

    def read_parquet(self, name: str) -> pd.DataFrame | None:
        p = self._p(name)
        return pd.read_parquet(p) if p.exists() else None

    def write_parquet(self, name: str, df: pd.DataFrame) -> None:
        tmp = self._p(name + ".tmp")
        df.to_parquet(tmp, index=False, compression="zstd")
        tmp.replace(self._p(name))

    def read_json(self, name: str, default=None):
        p = self._p(name)
        return json.loads(p.read_text()) if p.exists() else default

    def write_json(self, name: str, obj) -> None:
        tmp = self._p(name + ".tmp")
        tmp.write_text(json.dumps(obj, default=str))
        tmp.replace(self._p(name))

    # ---------------------------------------------------------------- fundamentals
    def fundamentals(self) -> dict[str, dict]:
        df = self.read_parquet("fundamentals.parquet")
        if df is None:
            return {}
        return {r.symbol: {"fetched_at": r.fetched_at, **json.loads(r.payload)} for r in df.itertuples()}

    def save_fundamentals(self, data: dict[str, dict]) -> None:
        rows = [{"symbol": s, "fetched_at": d.get("fetched_at"),
                 "payload": json.dumps({k: v for k, v in d.items() if k != "fetched_at"}, default=str)}
                for s, d in data.items()]
        self.write_parquet("fundamentals.parquet", pd.DataFrame(rows))

    # ---------------------------------------------------------------- run log
    def log_run(self, entry: dict) -> None:
        runs = self.read_json("runs.json", [])
        runs.append({"at": datetime.now(timezone.utc).isoformat(), **entry})
        self.write_json("runs.json", runs[-120:])
