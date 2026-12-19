"""Bounded DuckDB quote aggregation over immutable, integrity-checked history."""
import threading
import duckdb
from pfrt.datasets.model import utc

def aggregate_quotes(center, version, as_of, timeout_seconds=5):
    manifest = center.verify(version)
    if manifest.get('quality_status') != 'VALIDATED_SYNTHETIC':
        raise ValueError('QUALITY_REJECTED')
    if len(manifest['instruments']) > 10000:
        raise ValueError('DIRECTORY_LIMIT_EXCEEDED')
    file = manifest['files'].get('market_bar')
    if file is None:
        return []
    path = center.path(file['path'])
    before = path.stat()
    connection = duckdb.connect()
    connection.execute("set memory_limit='256MB'")
    connection.execute('set threads=2')
    timer = threading.Timer(timeout_seconds, connection.interrupt)
    timer.daemon = True
    timer.start()
    try:
        cursor = connection.execute('''
            WITH visible AS (
              SELECT * FROM read_parquet(?) WHERE available_at <= ?
              QUALIFY row_number() OVER (
                PARTITION BY instrument_id,period,trade_date,source
                ORDER BY revision DESC,available_at DESC)=1
            ), ranked AS (
              SELECT instrument_id,close,volume,turnover,trade_date,status,
                count(*) OVER (PARTITION BY instrument_id) AS history_count,
                row_number() OVER (PARTITION BY instrument_id ORDER BY trade_date DESC,source) AS rank
              FROM visible
            ) SELECT instrument_id,close,volume,turnover,trade_date,status,history_count
              FROM ranked WHERE rank=1 ORDER BY instrument_id
        ''', [str(path), utc(as_of)])
        rows = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
    except duckdb.InterruptException as error:
        raise TimeoutError('QUERY_EXECUTION_DEADLINE') from error
    finally:
        timer.cancel()
        timer.join()
        connection.close()
    after = path.stat()
    identity = lambda s: (s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    if identity(before) != identity(after):
        center.cache.pop(str(path), None)
        raise ValueError('MUTATED_DURING_QUERY')
    return rows
