"""Export the registered market API contract using an isolated synthetic store.

Usage: python scripts/export_market_openapi.py --output /path/to/market-openapi.json
No service is started and no real data or credentials are used.
"""
import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend/src"), str(ROOT / "fixtures/financial_golden")]

from center_fixture import fixture
from pfrt.datasets.center import Center
from pfrt.market.api import create_market_app


def export():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        version = Center(root / "data").publish_request(fixture(), "contract-export")
        app = create_market_app(
            root / "data", version, root / "preferences.sqlite",
            "contract-export-native-" + "n" * 32,
            "contract-export-web-" + "w" * 32,
        )
        try:
            return app.openapi()
        finally:
            asyncio.run(app.router.shutdown())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    schema = export()
    args.output.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Exported {len(schema['paths'])} registered API paths to {args.output}")


if __name__ == "__main__":
    main()
