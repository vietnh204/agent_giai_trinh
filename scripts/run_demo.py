import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.baseline import assess_case

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run synthetic-only baseline, no keys or network.")
    parser.add_argument("--case", default="DEMO_C001")
    args = parser.parse_args()
    try:
        print(json.dumps(assess_case(ROOT, args.case), ensure_ascii=True, indent=2))
    except (ValueError, OSError, KeyError):
        print("DEMO input validation failed. Run scripts/verify_package.py.", file=sys.stderr)
        raise SystemExit(2)
