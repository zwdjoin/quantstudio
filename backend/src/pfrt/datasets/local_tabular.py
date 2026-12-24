"""Read-only local tabular providers. Inputs are trusted operator-selected files."""
import csv
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import stat

from .model import day


def _regular(path):
    path=Path(path).absolute()
    if any(p.is_symlink() for p in (path,*path.parents)) or not stat.S_ISREG(path.stat().st_mode):
        raise ValueError('SOURCE_NOT_REGULAR')
    return path


def _identity(path):
    s=_regular(path).stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)


class _StableSource:
    stable_cursor=True
    def _init_path(self,path):
        self.path=_regular(path)
        self.identity=_identity(self.path)

    def check(self):
        if _identity(self.path)!=self.identity:raise ValueError('SOURCE_CHANGED')

    def source_fingerprint(self,cancelled):
        from .store import digest
        def check_cancelled():
            if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
        self.check()
        value=digest(self.path,check=check_cancelled)
        self.check()
        return value


def _select(row,request):
    date=day(row['trade_date'])
    return request.start<=date<=request.end and (not request.instruments or row['instrument_id'] in request.instruments)


class CsvProvider(_StableSource):
    """Sequential CSV, using a row-offset cursor. No unit conversion is performed."""
    def __init__(self,path,authorization,dataset,frequency):
        self._init_path(path);self.authorization=authorization
        self.dataset=dataset;self.frequency=frequency

    def scope(self,request):
        if (request.dataset,request.frequency)!=(self.dataset,self.frequency):
            raise ValueError('SOURCE_SCOPE')

    def verify_complete(self,request,records_seen,cancelled):
        self.scope(request);self.check()
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f,strict=True)
            count=0
            for row in reader:
                if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
                if _select(row,request):count+=1
        self.check()
        return count==records_seen

    def fetch_page(self,request):
        return self.fetch_page_cancelled(request,lambda:False)

    def fetch_page_cancelled(self,request,cancelled):
        self.scope(request)
        self.check()
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,encoding='utf-8-sig',newline='') as f:
            st=os.fstat(f.fileno())
            if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=self.identity:raise ValueError('SOURCE_CHANGED')
            # readline preserves tell()/seek() cookies even for quoted multiline records.
            lines=iter(f.readline,'')
            reader=csv.DictReader(lines,strict=True)
            if not reader.fieldnames or not {'trade_date','instrument_id'}<=set(reader.fieldnames):
                raise ValueError('CSV_HEADER')
            legacy_offset=0
            if request.cursor:
                if request.cursor.startswith('b:'):
                    offset=int(request.cursor[2:])
                    if offset<0:raise ValueError('CURSOR')
                    f.seek(offset)
                else:
                    # Existing preview cursors used row offsets.
                    legacy_offset=int(request.cursor)
                    if legacy_offset<0:raise ValueError('CURSOR')
            result=[]
            for position,row in enumerate(reader,1):
                if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
                if position<=legacy_offset:continue
                if _select(row,request):result.append(row)
                if len(result)==request.batch_size:
                    cursor='b:'+str(f.tell())
                    self.check()
                    return result,cursor
        self.check()
        return result,None


class SqliteProvider(_StableSource):
    """Keyset pages over an operator-supplied read-only table with integer id."""
    def __init__(self,path,authorization,dataset,frequency):
        self._init_path(path);self.authorization=authorization
        self.dataset=dataset;self.frequency=frequency

    def scope(self,request):
        if (request.dataset,request.frequency)!=(self.dataset,self.frequency):
            raise ValueError('SOURCE_SCOPE')

    def check(self):
        super().check()
        if any(Path(str(self.path)+suffix).exists() for suffix in ('-wal','-journal')):
            raise ValueError('SOURCE_ACTIVE_JOURNAL')

    def verify_complete(self,request,records_seen,cancelled):
        self.scope(request);self.check()
        clauses=['trade_date>=?','trade_date<=?'];args=[request.start,request.end]
        if request.instruments:
            clauses.append('instrument_id IN ('+','.join('?' for _ in request.instruments)+')')
            args.extend(request.instruments)
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
            validate_table(db)
            db.set_progress_handler(lambda:1 if cancelled() else 0,1000)
            count=db.execute('SELECT count(*) FROM bars WHERE '+' AND '.join(clauses),args).fetchone()[0]
        self.check()
        return count==records_seen

    def fetch_page(self,request):
        return self.fetch_page_cancelled(request,lambda:False)

    def fetch_page_cancelled(self,request,cancelled):
        self.scope(request)
        self.check()
        path=self.path
        if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-journal')):raise ValueError('SOURCE_ACTIVE_JOURNAL')
        cursor=int(request.cursor or '0')
        if request.cursor is not None:cursor=int(request.cursor)
        clauses=['trade_date>=?','trade_date<=?']
        args=[request.start,request.end]
        if request.cursor is not None:clauses.append('id>?');args.append(cursor)
        if request.instruments:
            clauses.append('instrument_id IN ('+','.join('?' for _ in request.instruments)+')')
            args.extend(request.instruments)
        args.append(request.batch_size+1)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
            validate_table(db)
            db.set_progress_handler(lambda:1 if cancelled() else 0,1000)
            db.row_factory=sqlite3.Row
            rows=[dict(r) for r in db.execute('SELECT * FROM bars WHERE '+' AND '.join(clauses)+' ORDER BY id LIMIT ?',args)]
        self.check()
        more=len(rows)>request.batch_size
        rows=rows[:request.batch_size]
        return rows,str(rows[-1]['id']) if more else None


def validate_table(db):
    columns=list(db.execute('PRAGMA table_info(bars)'))
    keys=[r for r in columns if r[5]]
    indexed_pk=any(r[3]=='pk' for r in db.execute('PRAGMA index_list(bars)'))
    if (not {'id','trade_date','instrument_id'}<={r[1] for r in columns}
            or indexed_pk or len(keys)!=1 or keys[0][1]!='id' or keys[0][2].upper()!='INTEGER'):
        raise ValueError('SOURCE_SCHEMA')
