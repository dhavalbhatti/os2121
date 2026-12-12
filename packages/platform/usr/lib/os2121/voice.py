"""Per-login microphone capture for Magnesium. PCM is discarded after recognition."""
import array
import json
import math
import os
import secrets
import selectors
import subprocess
import sys
import threading
import time

from common import check
import whisper_local

RATE = 16000
LIMIT = {"dictation": 24, "shortcut": 6, "ask": 24, "review": 24}
HELPER = "/usr/lib/os2121/voice-command"
lock = threading.Lock()
active = None


def inputs():
    try:
        rows = json.loads(check(["pactl", "--format=json", "list", "sources"]))
        default = check(["pactl", "get-default-source"])
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("The guest audio service is unavailable. Open Sound devices to check its connection.") from exc
    sources = []
    for row in rows:
        name = row.get("name", "")
        properties = row.get("properties") or {}
        if not name or name.endswith(".monitor") or properties.get("device.class") == "monitor":
            continue
        sources.append({"id": name, "label": row.get("description") or name, "muted": bool(row.get("mute"))})
    return {"sources": sources, "default": default}


def select_source(name):
    devices = inputs()
    if not isinstance(name, str) or not any(s["id"] == name for s in devices["sources"]):
        raise ValueError("This microphone has disconnected. Select an available input.")
    check(["pactl", "set-default-source", name])
    return name


class Recording:
    def __init__(self, source, mode, language='auto'):
        self.language=language
        self.id = secrets.token_hex(12)
        self.source = source
        self.mode = mode
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.data = {"id": self.id, "mode": mode, "state": "listening", "level": 0,
                     "seconds": 0, "text": "", "message": ""}

    def update(self, **values):
        with lock:
            self.data.update(values)

    def capture(self):
        maximum = RATE * 2 * LIMIT[self.mode]
        cmd = ["parec", "--raw", "--format=s16le", "--channels=1", "--rate=16000",
               "--latency-msec=60", "--device=" + self.source]
        pcm = bytearray()
        deadline = time.monotonic() + LIMIT[self.mode] + 2
        process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL)
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(process.stdout, selectors.EVENT_READ)
                last_audio = time.monotonic()
                while not self.stop.is_set() and len(pcm) < maximum and time.monotonic() < deadline:
                    if not sel.select(.12):
                        if time.monotonic() - last_audio > 2:
                            raise ValueError("The microphone supplied no audio. Check the guest input and VMware sound connection.")
                        continue
                    chunk = os.read(process.stdout.fileno(), min(8192, maximum - len(pcm)))
                    if not chunk:
                        raise ValueError("The microphone stopped delivering audio. Check the selected input in Sound devices.")
                    last_audio = time.monotonic()
                    offset = len(pcm)
                    pcm.extend(chunk)
                    samples = array.array("h")
                    begin = offset - offset % 2
                    end = len(pcm) - len(pcm) % 2
                    if end <= begin:
                        continue
                    samples.frombytes(pcm[begin:end])
                    if sys.byteorder != "little":
                        samples.byteswap()
                    peak = max(map(abs, samples))
                    # Map the incoming PCM peak from -60 dBFS to 0 dBFS onto a 0–100 meter.
                    db = 20 * math.log10(max(1, peak) / 32768)
                    level = max(0, min(100, round((db + 60) * 100 / 60)))
                    self.update(level=level, seconds=round(len(pcm)/(2*RATE), 1))
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            process.stdout.close()
        return pcm[:len(pcm)//2*2]

    def work(self):
        try:
            pcm = self.capture()
            if self.cancel.is_set():
                self.update(state="cancelled", level=0)
                return
            if len(pcm) < RATE // 2:
                raise ValueError("Too little audio was recorded. Start again and speak before pressing Finish.")
            self.update(state="processing", level=0)
            if self.mode in ('ask','review'):
                text=whisper_local.recognize(pcm,self.language,self.cancel)
            else:
                result = subprocess.run([HELPER, "--decode", self.mode], input=pcm, capture_output=True, timeout=50)
                if result.returncode:
                    raise ValueError(result.stderr.decode(errors="replace").strip()[:300] or "Speech recognition failed.")
                text = json.loads(result.stdout)["command"]
            if not text:
                raise ValueError("Speech was unclear. Try again or edit the prompt with the keyboard.")
            self.update(state="done", text=text)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            self.update(state="error", level=0, message=str(exc))
        finally:
            if self.cancel.is_set():
                self.update(state="cancelled", text="", level=0)


def start(mode,language="auto"):
    global active
    if mode in ('ask','review'):
        from screen_service import unlocked
        if not unlocked(): raise ValueError('Unlock the active desktop before recording.')
        if language not in whisper_local.LANGUAGES: raise ValueError('Choose a voice language.')
        if whisper_local.status()['state']!='ready':
            whisper_local.begin()
            raise ValueError('Preparing local speech recognition. Try again when the model is ready.')
    if mode not in LIMIT:
        raise ValueError("Choose dictation or desktop shortcut.")
    devices = inputs()
    if not devices["sources"]:
        raise ValueError("No microphone is visible to Debian. Check VMware’s sound input and macOS microphone permission.")
    source = next((s for s in devices["sources"] if s["id"] == devices["default"]), None)
    if source is None:
        raise ValueError("Choose a microphone from the Input menu.")
    if source["muted"]:
        raise ValueError("The selected microphone is muted. Unmute it in Sound devices.")
    rec = Recording(source["id"], mode, language)
    with lock:
        if active and active.data["state"] in ("listening", "processing"):
            raise ValueError("A recording is already active. Finish or cancel it first.")
        active = rec
    threading.Thread(target=rec.work, name="magnesium-voice", daemon=True).start()
    return {"id": rec.id}


def copy_text(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 16000:
        raise ValueError("The prompt must contain 1–16,000 characters.")
    # The long-lived GTK host owns the X11 clipboard. GTK operations stay on its main thread.
    import concurrent.futures
    from gi.repository import Gdk, GLib, Gtk
    result = concurrent.futures.Future()
    def assign():
        try:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(text, -1)
            result.set_result(True)
        except Exception as exc:
            result.set_exception(exc)
        return False
    GLib.idle_add(assign)
    return result.result(timeout=8)


def dispatch(method, args):
    if method=='model': return whisper_local.status()
    if method=='prepare': return whisper_local.begin()
    if method == "inputs":
        return inputs()
    if method == "select":
        return select_source(args.get("id"))
    if method == "start":
        return start(args.get("mode"),args.get("language","auto"))
    if method == "copy":
        return copy_text(args.get("text"))
    if method not in ("status", "stop", "cancel"):
        raise ValueError("Unknown voice action.")
    with lock:
        if not active or active.id != args.get("id"):
            raise ValueError("This recording is no longer active.")
        if active.mode in ('ask','review') and method=='status' and active.data['state']=='done':
            from screen_service import unlocked
            if not unlocked():
                active.data.update(state='cancelled',text='')
        if method == "stop":
            active.stop.set()
        if method == "cancel":
            active.cancel.set()
            active.stop.set()
        return dict(active.data)
