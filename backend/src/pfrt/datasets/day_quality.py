"""Privacy-safe quality aggregates for immutable local raw versions."""
from collections import Counter
import re

from .day_store import manifest_at, verified_path


def report(directory, version=None):
    root, manifest = manifest_at(directory, version)
    counts = Counter()
    groups = []
    for group, part in sorted(manifest['parts'].items()):
        verified_path(root, part)
        counts.update(part['counts'])
        groups.append({'partition': group, 'records': sum(part['counts'].values()),
                       'quality': dict(part['counts']), 'sha256': part['checksum']})
    result = dict(summary=manifest['summary'], quality=dict(counts), partitions=groups,
                  unit_status='UNVERIFIED', pit_eligible=False)
    return result
