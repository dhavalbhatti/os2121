"""List ZIPs locally and unpack regular entries into a fresh private directory."""
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
from zipfile import BadZipFile, ZipFile, is_zipfile

MAX_ARCHIVE = 256 * 1024 * 1024
MAX_UNPACKED = 512 * 1024 * 1024
MAX_MEMBERS = 10000


def archive(path):
    if path.suffix.lower() != '.zip' or not path.is_file():
        raise ValueError('Choose a ZIP archive.')
    if path.stat().st_size > MAX_ARCHIVE:
        raise ValueError('The ZIP viewer supports archives up to 256 MiB.')
    if not is_zipfile(path):
        raise ValueError('This ZIP could not be read.')
    return ZipFile(path)


def listing(path):
    with archive(path) as src:
        members = src.infolist()
        return dict(kind='archive', count=len(members), size=sum(i.file_size for i in members),
                    entries=[dict(name=i.filename, size=i.file_size, directory=i.is_dir()) for i in members[:250]])


def member_path(info):
    name = info.orig_filename
    if '\x00' in name or '\\' in name or ':' in name or name.startswith('/'):
        raise ValueError('This archive contains an unsupported path.')
    parts = name.rstrip('/').split('/')
    if len(parts) > 64 or any(p in ('', '.', '..') for p in parts):
        raise ValueError('This archive contains an unsupported path.')
    mode = stat.S_IFMT(info.external_attr >> 16)
    if info.flag_bits & 1 or mode not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ValueError('Extraction supports unencrypted regular files and folders.')
    return PurePosixPath(*parts)


def extract(path):
    with archive(path) as src:
        infos = src.infolist()
        if len(infos) > MAX_MEMBERS or sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise ValueError('The extraction limit is 10,000 items or 512 MiB.')
        paths = [member_path(info) for info in infos]
        directory = Path(tempfile.mkdtemp(prefix=(path.stem[:30].lstrip('.') or 'Archive') + '-', dir=path.parent))
        try:
            remaining = MAX_UNPACKED
            for info, rel in zip(infos, paths):
                dest = directory / rel
                if info.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with src.open(info) as data, dest.open('xb') as out:
                    while chunk := data.read(128 * 1024):
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise ValueError('Archive exceeds the extraction limit.')
                        out.write(chunk)
        except BaseException:
            shutil.rmtree(directory)
            raise
    return directory.name
