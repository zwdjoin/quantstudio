"""Local append-only quality reports for validated synthetic Center versions."""
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
import sqlite3
from .calendar_quality import evaluate_daily
from .center import Query
from .model import utc


class QualityReports:
    def __init__(self,path):
        self.path=path

    def _db(self):
        db=sqlite3.connect(self.path)
        db.execute('CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, version TEXT NOT NULL, created_at TEXT NOT NULL, body TEXT NOT NULL)')
        return db

    def save(self,report):
        body=json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)
        ident=hashlib.sha256(body.encode()).hexdigest()
        with closing(self._db()) as db,db:
            db.execute('INSERT OR IGNORE INTO reports VALUES(?,?,?,?)',
                       (ident,report['dataset_version'],report['checked_at'],body))
        return dict(id=ident,report=report)

    def list(self,version,limit=25):
        if not 1<=limit<=100:raise ValueError('QUALITY_LIMIT')
        with closing(self._db()) as db:
            return [dict(id=r[0],checked_at=r[1]) for r in db.execute(
                'SELECT id,created_at FROM reports WHERE version=? ORDER BY created_at DESC,id DESC LIMIT ?',
                (version,limit))]

    def get(self,ident):
        with closing(self._db()) as db:
            row=db.execute('SELECT body FROM reports WHERE id=?',(ident,)).fetchone()
        return json.loads(row[0]) if row else None


def run_synthetic_report(center,store,calendars,evidence,request,*,allow_synthetic=False):
    manifest=center.verify(request['version'],strict=True)
    # Current Center reader only admits synthetic snapshots. Never interpret Raw units here.
    if (manifest.get('source'),manifest.get('license'),manifest.get('quality_status'))!=(
            'synthetic-m11','project-test-only','VALIDATED_SYNTHETIC'):
        raise ValueError('QUALITY_DATASET_NOT_ADMITTED')
    cal=calendars.get(request['calendar_id'],request['calendar_version']) if calendars else None
    if cal is None:raise ValueError('QUALITY_CALENDAR_NOT_FOUND')
    instrument=next((m for m in manifest['master'] if m['instrument_id']==request['instrument_id']),None)
    if instrument is None or (instrument['exchange'],instrument['asset_type'])!=(cal.market,cal.asset_type):
        raise ValueError('QUALITY_INSTRUMENT_SCOPE')
    e=evidence.get(request['version'],manifest['source'],cal.market,cal.asset_type,request['instrument_id']) if evidence else None
    usable=e is not None and utc(e.available_at)<=utc(request['as_of']) and (e.status=='OFFICIAL_VERIFIED' or allow_synthetic and e.status=='SYNTHETIC')
    query=Query(version=request['version'],dataset='market_bar',as_of=request['as_of'],
                instruments=[request['instrument_id']],start=request['start'],end=request['end'],limit=10000)
    rows=center.fetch(query,strict=True)
    report=evaluate_daily(rows,dataset_version=request['version'],source=manifest['source'],market=cal.market,
        asset_type=cal.asset_type,start=request['start'],end=request['end'],calendar=cal,
        instrument_id=request['instrument_id'],instrument_status=e.instrument_days if usable else {},
        observed_through=e.observed_through if usable else request['start'],
        checked_at=datetime.now(timezone.utc).isoformat(),as_of=request['as_of'],status_evidence=e.sha256 if usable else None,
        watermark_evidence=e.sha256 if usable else None,synthetic=allow_synthetic)
    report['evidence_version']=e.version if usable else None
    report['calendar_evidence']=cal.evidence_sha256 if report['calendar_status']=='EVIDENCED' else None
    report['classification']='SYNTHETIC_CENTER'
    report['as_of']=request['as_of']
    report['instrument_id']=request['instrument_id']
    return store.save(report)
