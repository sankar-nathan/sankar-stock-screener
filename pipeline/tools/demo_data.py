"""Generate DEMO data (fictional companies) so the website can be developed offline.

    python tools/demo_data.py --out ../web/public/data
Never deploy this: the real site runs `python -m sankar_stock_screener.run`.
"""
import argparse, json, logging, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sankar_stock_screener.fake_sources import FakeSources
from sankar_stock_screener.run import run

ap = argparse.ArgumentParser(); ap.add_argument("--out", default="../web/public/data"); ap.add_argument("--n", type=int, default=150)
a = ap.parse_args()
logging.basicConfig(level=logging.INFO)
with tempfile.TemporaryDirectory() as store:
    run(store, a.out, sources=FakeSources(a.n), throttle=0)
meta_p = Path(a.out) / "meta.json"
meta = json.loads(meta_p.read_text()); meta["demo"] = True; meta["sources"] = ["DEMO — fictional, randomly generated data"]
meta_p.write_text(json.dumps(meta))
print("demo data written to", a.out)
