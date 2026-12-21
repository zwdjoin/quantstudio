"""Verified, non-destructive backups for the local raw TDX store."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import argparse

from .catalog import external_root
from .day_store import manifest_at, verified_path
from .store import fsync_dir


def _store_root(value):
    path = external_root(value)
    root = path if (path/'catalog.sqlite').is_file() else path/'tdx-raw'
    if root.is_symlink() or not (root/'catalog.sqlite').is_file():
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
    lock_path=src/'writer.lock'
    if lock_path.exists():
        lock_file=open(lock_path,'rb')
    else:
        lock_file=None
    try:
        if lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_SH)
        result = _validated(src)
    finally:
        if lock_file: lock_file.close()
    required = (src/'catalog.sqlite').stat().st_size + sum(
        (src/'versions'/f"{part['id']}.parquet").stat().st_size
        for _, manifest in _manifests(src) for part in manifest['parts'].values())
    parent=dst.parent
    while not parent.exists() and parent!=parent.parent:
        parent=parent.parent
    return dict(**result, destination_available_bytes=shutil.disk_usage(parent).free,
                estimated_bytes=required, destination=str(dst.parent))


def _manifests(root):
    with sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro', uri=True) as db:
        yield from ((row[0], json.loads(row[1])) for row in
                    db.execute('SELECT version,manifest FROM day_versions ORDER BY rowid'))


def backup(source, destination):
    src = _store_root(source)
    dst = external_root(destination) / 'tdx-raw'
    if dst.exists() or dst in src.parents or src in dst.parents:
        raise ValueError('DESTINATION_MUST_BE_NEW_AND_INDEPENDENT')
    dst.parent.mkdir(parents=True, exist_ok=True)
    lock_path=src/'writer.lock'
    if lock_path.exists():
        lock_file=open(lock_path,'rb')
    else:
        lock_file=None
    with (lock_file or open(src/'catalog.sqlite','rb')) as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        report = _validated(src)
        stage = Path(tempfile.mkdtemp(prefix='.tdx-backup-', dir=dst.parent))
        try:
            shutil.copytree(src/'versions', stage/'versions', copy_function=shutil.copy2)
            with sqlite3.connect(src/'catalog.sqlite') as db, sqlite3.connect(stage/'catalog.sqlite') as out:
                db.backup(out)
                if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('BACKUP_CATALOG_INTEGRITY')
            if (stage/'writer.lock').exists():
                raise ValueError('BACKUP_LOCK_UNEXPECTED')
            (stage/'writer.lock').touch(mode=0o600)
            copied = _validated(stage)
            if copied != report:
                raise ValueError('BACKUP_VERIFY_MISMATCH')
            fsync_dir(stage/'versions')
            fsync_dir(stage)
            os.rename(stage, dst)
            fsync_dir(dst.parent)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    return dict(destination=str(dst.parent.parent), **report)


def restore(backup_directory, destination):
    src = _store_root(backup_directory)
    dst = external_root(destination)
    dst = dst/'tdx-raw'
    if dst.exists() or dst in src.parents or src in dst.parents:
        raise ValueError('DESTINATION_MUST_BE_NEW_AND_INDEPENDENT')
    report = _validated(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.tdx-restore-', dir=dst.parent))
    try:
        shutil.copytree(src/'versions', stage/'versions', copy_function=shutil.copy2)
        with sqlite3.connect((src/'catalog.sqlite').as_uri()+'?mode=ro', uri=True) as db, sqlite3.connect(stage/'catalog.sqlite') as out:
            db.backup(out)
        (stage/'writer.lock').touch(mode=0o600)
        restored = _validated(stage)
        if restored != report:
            raise ValueError('RESTORE_VERIFY_MISMATCH')
        fsync_dir(stage/'versions')
        fsync_dir(stage)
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
