"""Verified, non-destructive backups for the local raw TDX store."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import argparse
from contextlib import nullcontext

from .catalog import external_root
from .day_store import _store_lock, manifest_at, verified_path
from .store import fsync_dir


def _store_root(value):
    path = external_root(value)
    root = path if (path/'catalog.sqlite').is_file() else path/'tdx-raw'
    if root.is_symlink() or (root/'catalog.sqlite').is_symlink() or not (root/'catalog.sqlite').is_file():
        raise ValueError('NO_CATALOG')
    return root


def _validated(root):
    with sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro', uri=True) as db:
        integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity != 'ok':
            raise ValueError('CATALOG_INTEGRITY')
        versions = []
        for version, text in db.execute('SELECT version,manifest FROM day_versions ORDER BY rowid'):
            manifest = json.loads(text)
            if manifest['summary']['version'] != version:
                raise ValueError('MANIFEST_VERSION')
            for part in manifest['parts'].values():
                verified_path(root, part)
            versions.append(manifest['summary'])
        if not versions:
            raise ValueError('NO_VERSION')
        return dict(versions=len(versions), latest=versions[-1])


def preview(source, destination):
    src, dst = _store_root(source), external_root(destination)
    dst = dst/'tdx-raw'
    if dst.exists() or dst in src.parents or src in dst.parents:
        raise ValueError('DESTINATION_MUST_BE_NEW_AND_INDEPENDENT')
    with _store_lock(src):
        result = _validated(src)
        references = _part_references(src)
        required = (src/'catalog.sqlite').stat().st_size + sum(
            (src/'versions'/(ident+'.parquet')).stat().st_size for ident in references)
    parent=dst.parent
    while not parent.exists() and parent!=parent.parent:
        parent=parent.parent
    return dict(**result, destination_available_bytes=shutil.disk_usage(parent).free,
                estimated_bytes=required, destination=str(dst.parent))


def _manifests(root):
    with sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro', uri=True) as db:
        yield from ((row[0], json.loads(row[1])) for row in
                    db.execute('SELECT version,manifest FROM day_versions ORDER BY rowid'))


def _part_references(root):
    references = {}
    for _, manifest in _manifests(root):
        for part in manifest['parts'].values():
            ident, checksum = part['id'], part['checksum']
            if ident in references and references[ident] != checksum:
                raise ValueError('PARTITION_REFERENCE_CONFLICT')
            references[ident] = checksum
    return references


def _copy_referenced_parts(source, target):
    target.mkdir(mode=0o700)
    references = _part_references(source)
    for ident, checksum in references.items():
        path = verified_path(source, {'id': ident, 'checksum': checksum})
        copied = target/(ident+'.parquet')
        shutil.copy2(path, copied)
        os.chmod(copied, 0o600)
    return len(references)


def backup(source, destination, *, before_publish=nullcontext):
    src = _store_root(source)
    dst = external_root(destination) / 'tdx-raw'
    if dst.exists() or dst in src.parents or src in dst.parents:
        raise ValueError('DESTINATION_MUST_BE_NEW_AND_INDEPENDENT')
    dst.parent.mkdir(parents=True, exist_ok=True)
    with _store_lock(src):
        report = _validated(src)
        stage = Path(tempfile.mkdtemp(prefix='.tdx-backup-', dir=dst.parent))
        try:
            _copy_referenced_parts(src, stage/'versions')
            with sqlite3.connect(src/'catalog.sqlite') as db, sqlite3.connect(stage/'catalog.sqlite') as out:
                db.backup(out)
                if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('BACKUP_CATALOG_INTEGRITY')
            os.chmod(stage/'catalog.sqlite', 0o600)
            if (stage/'writer.lock').exists():
                raise ValueError('BACKUP_LOCK_UNEXPECTED')
            (stage/'writer.lock').touch(mode=0o600)
            copied = _validated(stage)
            if copied != report:
                raise ValueError('BACKUP_VERIFY_MISMATCH')
            fsync_dir(stage/'versions')
            fsync_dir(stage)
            with before_publish():
                os.rename(stage, dst)
                fsync_dir(dst.parent)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    return dict(destination=str(dst.parent.parent), **report)


def restore(backup_directory, destination, *, before_publish=nullcontext):
    src = _store_root(backup_directory)
    dst = external_root(destination)
    dst = dst/'tdx-raw'
    if dst.exists() or dst in src.parents or src in dst.parents:
        raise ValueError('DESTINATION_MUST_BE_NEW_AND_INDEPENDENT')
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.tdx-restore-', dir=dst.parent))
    try:
        with _store_lock(src):
            report = _validated(src)
            _copy_referenced_parts(src, stage/'versions')
            with sqlite3.connect((src/'catalog.sqlite').as_uri()+'?mode=ro', uri=True) as db, sqlite3.connect(stage/'catalog.sqlite') as out:
                db.backup(out)
            os.chmod(stage/'catalog.sqlite', 0o600)
        (stage/'writer.lock').touch(mode=0o600)
        restored = _validated(stage)
        if restored != report:
            raise ValueError('RESTORE_VERIFY_MISMATCH')
        fsync_dir(stage/'versions')
        fsync_dir(stage)
        with before_publish():
            os.rename(stage, dst)
            fsync_dir(dst.parent)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return dict(destination=str(dst.parent.parent), **restored)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    for name in ('preview','backup','restore'):
        command=commands.add_parser(name)
        command.add_argument('source')
        command.add_argument('destination')
    args=parser.parse_args()
    result={'preview':preview,'backup':backup,'restore':restore}[args.command](args.source,args.destination)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
