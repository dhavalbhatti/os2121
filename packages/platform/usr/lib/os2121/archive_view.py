"""Create and inspect local ZIPs, or unpack them into a fresh private directory."""
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, is_zipfile

MAX_ARCHIVE = 256 * 1024 * 1024
MAX_UNPACKED = 512 * 1024 * 1024
MAX_MEMBERS = 10000


def create(directory, names, filename):
    def valid_name(value):
        return isinstance(value, str) and value not in ('', '.', '..') and not any(c in value for c in ('/', '\\', ':', '\x00'))
    if not valid_name(filename) or filename.startswith('.') or not filename.lower().endswith('.zip'):
        raise ValueError('Enter a ZIP filename ending in .zip.')
    if len(os.fsencode(filename)) > 255:
        raise ValueError('Use a shorter ZIP filename.')
    if not isinstance(names, list) or not 1 <= len(names) <= MAX_MEMBERS or not all(valid_name(n) and not n.startswith('.') for n in names):
        raise ValueError('Choose files or folders in the current location.')
    destination = directory / filename
    if os.path.lexists(destination):
        raise ValueError('That filename already exists. Choose another ZIP name.')
    count = size = 0
    with tempfile.NamedTemporaryFile(dir=directory, prefix='.os2121-zip-', mode='w+b') as temp:
        with ZipFile(temp, 'w', compression=ZIP_DEFLATED, compresslevel=1) as archive:
            def add(parent, name, prefix, depth):
                nonlocal count, size
                count += 1
                if count > MAX_MEMBERS or depth > 64:
                    raise ValueError('The ZIP limit is 10,000 items and 64 folder levels.')
                if not valid_name(name):
                    raise ValueError('A selected item has a filename that cannot be stored in this ZIP.')
                member = prefix + name
                before = os.stat(name, dir_fd=parent, follow_symlinks=False)
                is_dir = stat.S_ISDIR(before.st_mode)
                if not is_dir and not stat.S_ISREG(before.st_mode):
                    raise ValueError(f'ZIP creation supports regular files and folders. Remove {member} from the selection.')
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                fd = os.open(name, flags | (os.O_DIRECTORY if is_dir else 0), dir_fd=parent)
                try:
                    st = os.fstat(fd)
                    if not os.path.samestat(before, st):
                        raise ValueError('A selected item changed while creating the ZIP. Try again.')
                    if is_dir:
                        archive.writestr(member+'/', b'')
                        with os.scandir(fd) as children:
                            for child in children:
                                add(fd, child.name, member+'/', depth+1)
                    else:
                        if size + st.st_size > MAX_UNPACKED:
                            raise ValueError('Choose up to 512 MiB of source files.')
                        with os.fdopen(fd, 'rb', closefd=False) as src, archive.open(member, 'w') as out:
                            while chunk := src.read(128 * 1024):
                                size += len(chunk)
                                if size > MAX_UNPACKED or temp.tell() > MAX_ARCHIVE:
                                    raise ValueError('Choose fewer files. Limits are 512 MiB of content and a 256 MiB ZIP.')
                                out.write(chunk)
                        if os.fstat(fd).st_mtime_ns != st.st_mtime_ns:
                            raise ValueError('A selected file changed while creating the ZIP. Try again.')
                finally:
                    os.close(fd)
            root = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                for name in dict.fromkeys(names):
                    add(root, name, '', 1)
            finally:
                os.close(root)
        if temp.tell() > MAX_ARCHIVE:
            raise ValueError('The new ZIP exceeds 256 MiB. Choose fewer files.')
        temp.flush()
        os.fsync(temp.fileno())
        try:
            os.link(temp.name, destination)
        except FileExistsError:
            raise ValueError('That filename already exists. Choose another ZIP name.') from None
    return filename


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
