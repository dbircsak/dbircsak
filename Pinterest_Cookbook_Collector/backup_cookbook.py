"""Create and verify a portable ZIP backup of the cookbook workspace."""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path


EXCLUDED_DIRS = {'.git', '.agents', '.codex', '.aws', '.browser-packages',
                 '.venv', 'venv', '__pycache__', '.pytest_cache', '.mypy_cache',
                 '.ruff_cache', '.vscode', '.idea', 'node_modules', 'backups',
                 'firefox-profile', '.auth'}
SECRET_NAMES = {'credentials.json', 'secrets.json', 'storagestate.json', 'logins.json', 'key4.db'}
ALREADY_COMPRESSED = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.pdf', '.zip', '.gz', '.mp4'}
METADATA_NAME = 'COOKBOOK_BACKUP_INFO.json'


def excluded_file(path):
    name = path.name.lower()
    return ((name == '.env' or name.startswith('.env.')) and name != '.env.example'
            or name in SECRET_NAMES or name.startswith('cookies.sqlite')
            or name.endswith(('.pem', '.key', '.pyc', '.pyo', '.tmp', '.log'))
            or (name.startswith('cookbook_backup_') and name.endswith('.zip')))


def backup_files(root, output):
    root, output = root.resolve(), output.resolve()
    files = []
    def fail_on_walk_error(error):
        raise error
    for current, directories, names in os.walk(root, followlinks=False, onerror=fail_on_walk_error):
        folder = Path(current)
        directories[:] = sorted(d for d in directories if d.lower() not in EXCLUDED_DIRS and not (folder / d).is_symlink())
        for name in sorted(names):
            path = folder / name
            if path.is_symlink() or not path.is_file() or excluded_file(path) or path.resolve() == output:
                continue
            relative = path.relative_to(root).as_posix()
            if relative == METADATA_NAME:
                # Recreate archive metadata instead of retaining an older restored copy.
                continue
            files.append((path, relative))
    return files


def create_backup(root, output):
    root, output = root.resolve(), output.resolve()
    if not (root / 'cookbook_data').is_dir():
        raise ValueError('Workspace does not contain cookbook_data: ' + str(root))
    files = backup_files(root, output)
    if not files:
        raise ValueError('No files found to back up')
    output.parent.mkdir(parents=True, exist_ok=True)
    print(f'Backing up {len(files)} files to {output}', flush=True)
    records = []
    created = False
    try:
        with output.open('xb') as stream:
            created = True
            with zipfile.ZipFile(stream, 'w', allowZip64=True, strict_timestamps=False) as archive:
                for number, (path, relative) in enumerate(files, 1):
                    before = path.stat()
                    info = zipfile.ZipInfo.from_file(path, relative, strict_timestamps=False)
                    info.compress_type = zipfile.ZIP_STORED if path.suffix.lower() in ALREADY_COMPRESSED else zipfile.ZIP_DEFLATED
                    digest = hashlib.sha256()
                    with path.open('rb') as source, archive.open(info, 'w', force_zip64=before.st_size >= 2_000_000_000) as target:
                        while True:
                            chunk = source.read(1024 * 1024)
                            if not chunk:
                                break
                            digest.update(chunk)
                            target.write(chunk)
                    after = path.stat()
                    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                        raise RuntimeError('File changed during backup; close active programs and retry: ' + relative)
                    records.append({'path': relative, 'size_bytes': before.st_size, 'sha256': digest.hexdigest()})
                    if number % 100 == 0 or number == len(files):
                        print(f'Archived {number}/{len(files)} files...', flush=True)
                metadata = {'format_version': 1, 'created_utc': datetime.now(timezone.utc).isoformat(),
                            'file_count': len(records), 'files': records,
                            'excluded': 'Git metadata, caches, environments, browser profiles, backups, temporary files, and local credentials.'}
                archive.writestr(METADATA_NAME, json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', compress_type=zipfile.ZIP_DEFLATED)
        print('Verifying archive contents...', flush=True)
        with zipfile.ZipFile(output, 'r') as archive:
            corrupt = archive.testzip()
            if corrupt:
                raise RuntimeError('Archive verification failed for: ' + corrupt)
            if len(archive.infolist()) != len(files) + 1:
                raise RuntimeError('Archive file count did not match the source')
    except Exception:
        if created:
            output.unlink(missing_ok=True)
        raise
    print(f'Backup verified: {output} ({output.stat().st_size / 1048576:.1f} MiB)', flush=True)
    print('Save a copy outside this project folder.', flush=True)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='ZIP path (default: backups/cookbook_backup_TIMESTAMP.zip)')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    output = args.output or root / 'backups' / ('cookbook_backup_' + stamp + '.zip')
    try:
        create_backup(root, output)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print('Backup failed:', exc, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
