"""Local, single-writer catalog projections. No data moves or root paths in reports."""
import json
import shutil
from pathlib import Path


def external_root(value):
    root = Path(value).expanduser()
    if not root.is_absolute() or '..' in root.parts or root.is_symlink():
        raise ValueError('UNSAFE_DATA_ROOT')
    # Resolve system aliases such as /var on macOS before checking repository ancestry.
    root = root.resolve()
    if any((parent / '.git').exists() for parent in (root, *root.parents)):
        raise ValueError('REPOSITORY_DATA_ROOT')
    return root


class LocalCatalog:
    reserve_bytes = 64 * 1024**2

    @classmethod
    def from_external_root(cls, root):
        return cls(external_root(root))

    def require_space(self, additional_bytes):
        if shutil.disk_usage(self.root).free < self.reserve_bytes + additional_bytes:
            raise OSError('INSUFFICIENT_DISK_SPACE')

    def catalog_summary(self, limit=50):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('VERSION_LIST_LIMIT')
        usage = shutil.disk_usage(self.root)
        versions = []
        with self.db() as db:
            db.execute('BEGIN')
            count = db.execute('SELECT count(*) FROM snapshots').fetchone()[0]
            for version, text in db.execute(
                'SELECT id, manifest FROM snapshots ORDER BY rowid DESC LIMIT ?', (limit,)
            ):
                manifest = json.loads(text)
                assets = [
                    dict(dataset=name, bytes=self.path(file['path']).stat().st_size,
                         sha256=file['sha256'], rows=file.get('rows'))
                    for name, file in manifest['files'].items() if file
                ]
                versions.append(dict(version=version, source=manifest['source'],
                                     license=manifest['license'], assets=assets,
                                     quality_status=manifest['quality_status']))
        return dict(free_bytes=usage.free, total_bytes=usage.total,
                    reserve_bytes=self.reserve_bytes, version_count=count, versions=versions)

    def migration_preview(self, destination):
        """Size a copy into a fresh external directory. Pause writers for a stable estimate."""
        target = external_root(destination)
        if target.is_relative_to(self.root) or target.exists():
            raise ValueError('DESTINATION_NOT_FRESH')
        ancestor = next(p for p in target.parents if p.exists())
        if not ancestor.is_dir():
            raise ValueError('INVALID_DESTINATION')
        free = shutil.disk_usage(ancestor).free
        size = count = 0
        pending = [self.root]
        while pending:
            for item in pending.pop().iterdir():
                if item.is_symlink():
                    raise ValueError('SYMLINK')
                if item.is_dir():
                    pending.append(item)
                elif item.is_file():
                    size += item.stat().st_size
                    count += 1
                else:
                    raise ValueError('UNSUPPORTED_ENTRY')
        return dict(files=count, bytes=size, free_bytes=free,
                    sufficient_space=free >= size + self.reserve_bytes)
