"""Provision a pinned multilingual model per user without blocking login or APT."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request

MODEL='ggml-base-q5_1.bin'
SIZE=59707625
DIGEST='422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898'
URL='https://huggingface.co/ggerganov/whisper.cpp/resolve/{}/'+MODEL
VERSIONS=('5359861c739e955e79d9a303bcbc70fb988958b1','main')
CACHE=Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'os2121/voice'
RUNTIME=Path(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/'+str(os.getuid()))/'os2121'
STATUS=RUNTIME/'voice-install.json'
LANGUAGES=('auto','en','hi','gu')


def engine():
    arch={'aarch64':'arm64','arm64':'arm64','x86_64':'amd64'}.get(platform.machine(),'')
    return Path('/usr/lib/os2121')/('whisper-'+arch)


def report(stage, percent=0):
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=RUNTIME,delete=False) as f:
        json.dump({'state':stage,'percent':percent,'at':time.time()},f)
    os.replace(f.name,STATUS)


def status():
    try:
        current=json.loads(STATUS.read_text())
        if current['state']=='ready' and (CACHE/MODEL).stat().st_size==SIZE and engine().is_file():
            return current
        if current['state']=='downloading' and time.time()-current['at']<75:
            return current
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return dict(state='missing',percent=0)


def valid(path):
    try:
        if path.is_symlink() or path.stat().st_size!=SIZE:
            return False
        with path.open('rb') as f:
            return hashlib.file_digest(f,'sha256').hexdigest()==DIGEST
    except OSError:
        return False


def download(url):
    digest=hashlib.sha256()
    length=0
    part=CACHE/(MODEL+'.part')
    start=time.monotonic()
    with contextlib.suppress(FileNotFoundError):
        part.unlink()
    try:
        with urllib.request.urlopen(url,timeout=40) as response, part.open('xb') as f:
            if not response.geturl().startswith('https://'):
                raise ValueError('HTTPS required')
            while block:=response.read(512*1024):
                length+=len(block)
                if length>SIZE or time.monotonic()-start>420:
                    raise ValueError('Model download exceeded limits')
                digest.update(block)
                f.write(block)
                report('downloading',min(99,length*100//SIZE))
            f.flush()
            os.fsync(f.fileno())
        if length!=SIZE or digest.hexdigest()!=DIGEST:
            raise ValueError('Model checksum mismatch')
        os.replace(part,CACHE/MODEL)
    finally:
        part.unlink(missing_ok=True)


def prepare():
    os.umask(0o077)
    CACHE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (CACHE/'install.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return
        if not engine().is_file():
            report('missing')
            return
        if not valid(CACHE/MODEL):
            import http.client
            for ref in VERSIONS:
                report('downloading')
                try:
                    download(URL.format(ref))
                    break
                except (ValueError,OSError,http.client.HTTPException):
                    continue
            else:
                report('missing')
                return
        report('ready',100)


def begin():
    if status()['state']=='missing':
        subprocess.Popen(['/usr/bin/nice','-n','10','/usr/bin/python3','-I',str(Path(__file__).resolve()),'prepare'],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    return status()


def recognize(pcm, language, cancelled):
    if language not in LANGUAGES:
        raise ValueError('Choose a supported language.')
    if not valid(CACHE/MODEL):
        report('missing')
        raise ValueError('Local speech model unavailable. Retry the download in Voice input.')
    # The decoder runs at low priority with at most two inference threads.
    argv=['/usr/bin/nice','-n','12',str(engine()),str(CACHE/MODEL),language]
    with subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        end=time.monotonic()+100
        first=True
        while True:
            if cancelled.is_set() or time.monotonic()>end:
                proc.kill()
                proc.communicate()
                if cancelled.is_set(): return ''
                raise ValueError('Recognition timed out. Try a shorter phrase or select a language.')
            try:
                data,_=proc.communicate(input=pcm if first else None,timeout=.25)
                break
            except subprocess.TimeoutExpired:
                first=False
        if proc.returncode==3:return ''
        if proc.returncode:
            raise ValueError('Local speech recognition could not start. Check for OS2121 updates.')
        return ' '.join(data.decode('utf-8',errors='replace').split())[:16000]


if __name__=='__main__' and sys.argv[1:]==['prepare']:
    prepare()
