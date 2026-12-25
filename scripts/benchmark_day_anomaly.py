"""Synthetic-only streaming benchmark; never accepts a real source directory."""
import json
import resource
import tempfile
import time
from pathlib import Path
from pfrt.datasets.day_anomaly import analyze
from pfrt.datasets.tdx import DAY


def run(records):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        for name in ('sh000001.day', 'sz000001.day'):
            with (root/name).open('wb') as stream:
                for block_index in range(records // 2000):
                    block = b''.join(DAY.pack(20240229, 10, 12, 9, 11, 1.0, 1,
                                              ((block_index * 1000 + index) * 2654435761) & 0xffffffff)
                                     for index in range(1000))
                    stream.write(block)
        start = time.perf_counter()
        report = analyze(root)
        seconds = time.perf_counter() - start
        assert report['records'] == records
        assert report['file_totals']['succeeded'] == 2
        return {'synthetic': True, 'distribution': 'deterministic varied uint32 opaque field; repeated dates; all records remain synthetic',
                'records': records, 'files': 2,
                'seconds': seconds, 'records_per_second': records/seconds,
                'peak_rss_native_units': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                'rss_units': 'bytes on macOS; KiB on Linux',
                'tail_counts': report['tail_zero_nonzero']}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--records', type=int, choices=(10000, 1000000), required=True)
    print(json.dumps(run(parser.parse_args().records), sort_keys=True))
