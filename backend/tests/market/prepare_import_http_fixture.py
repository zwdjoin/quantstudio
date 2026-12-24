"""Prepare an isolated synthetic M1.2 store and one revision-only JSON import."""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
selected_file = Path(sys.argv[2])
repo = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo / 'fixtures/financial_golden'))
from center_fixture import fixture
from pfrt.datasets.center import Center

base = fixture()
if '--day-gap' in sys.argv:
    base['market_bar'].pop(11)  # CSV gap
    base['market_bar'].pop(10)  # Third equity, first trading day.
Center(root / 'data').publish_request(base, 'http-e2e-initial')
selected = fixture()
selected['facts'] = []
selected['actions'] = []
selected['factors'] = []
row = dict(selected['market_bar'][0], close='11', high='12', revision=2,
           available_at='2024-01-04T08:00:00Z')
selected['market_bar'] = [row]
selected_file.write_text(json.dumps(selected, separators=(',', ':')), encoding='utf-8')
