"""Point-in-time screen on the published daily universe, never on the demo ticker."""
from pathlib import Path
import json
import os
import re
import secrets
import tempfile

from round3.core.hashing import sha256_file
from round4.core.indicators import calc, VERSION


def screen(store, version, date, window):
    calendar = store.manifest(version)['calendar']
    if date not in calendar or type(window) is not int or not 2 <= window <= len(calendar):
        raise ValueError('INVALID_SCREEN')
    cutoff = date + 'T23:59:59Z'
    end = calendar.index(date) + 1
    sessions = calendar[max(0, end-window):end]
    history = {}
    for row in store.query(version, 'bars', cutoff):
        day = str(row['date'])
        if day <= date:
            history.setdefault(row['instrument_id'], {})[day] = row
    matches = []
    for symbol, bars in sorted(history.items()):
        rows = [bars.get(day) for day in sessions]
        if len(rows) < window or any(
            not r or not r['listed'] or r['delisted'] or r['suspended']
            or r['quality'] != 'VALID' for r in rows
        ):
            continue
        closes = [r['close'] for r in rows]
        ma = calc('MA', closes, window)[-1]
        if ma is not None and closes[-1] > ma:
            matches.append(dict(instrument_id=symbol, close=closes[-1], ma=ma))
    return dict(version=version, date=date, cutoff=cutoff, window=window,
                indicator_version=VERSION, rule='raw-close-above-ma-contiguous-v1',
                screen_hash=sha256_file(Path(__file__)), matches=matches)


def save(root, result):
    run = secrets.token_hex(12)
    with tempfile.NamedTemporaryFile(dir=root, mode='w', delete=False) as tmp:
        try:
            json.dump(result, tmp, allow_nan=False, indent=2)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(tmp.name, root / (run + '.json'))
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return dict(run_id=run, result=result)


def runs(root):
    return sorted((p for p in root.glob('*.json') if re.fullmatch('[0-9a-f]{24}', p.stem)
                   and not p.is_symlink() and p.is_file()), key=lambda p: p.stat().st_mtime_ns,
                  reverse=True)
