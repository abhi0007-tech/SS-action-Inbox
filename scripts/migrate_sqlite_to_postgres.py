"""Copy the legacy database without modifying it; screenshots stay in place."""
import argparse
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))

from app.database import engine
from app.import_sqlite import import_sqlite

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, default=root / "backend/data/inbox.db")
args = parser.parse_args()
try:
    counts = import_sqlite(args.source, engine)
except ValueError as error:
    raise SystemExit(str(error))
finally:
    engine.dispose()
print("Imported records: " + ", ".join(f"{name}={count}" for name, count in counts.items()))
print("The original SQLite file and uploaded images were not modified.")
