"""Writing movie files with FFmpeg: frames go through a pipe, in chunks, so an interrupted movie can be continued.

The movie is written as name.partial.000.mp4, name.partial.001.mp4, ... (a new chunk every `chunk_frames` frames).
name.partial.json records the settings and the chunks that are complete. At the end the chunks are joined without
re-encoding (FFmpeg concat demuxer, stream copy) and the result is renamed to the final name. Every chunk starts with
a key frame, so the join is exact.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
import weakref

import numpy as np

from .common import UserError, __version__, still_running, this_process

CHUNK_FRAMES = 300
PICTURE_VERSION = 15  # raised when the same settings and data give other pictures (the app's version may stay the same)

# name: (file suffix, extension, pixel format fed to FFmpeg, encoder arguments)
SIZES = {"larger": 18, "balanced": 20, "smaller": 23}
H265_CRF = {"larger": 21, "balanced": 24, "smaller": 27}


NO_FFMPEG = ("FFmpeg, the program that writes the video files, was not found. Update TomoReveal's conda environment "
             "(it installs FFmpeg with the package imageio-ffmpeg), then try again.")


class EncoderError(RuntimeError):
    """FFmpeg failed while writing or joining a movie. returncode: FFmpeg's exit status (negative: the signal that stopped it)."""

    def __init__(self, text, returncode=None):
        super().__init__(text); self.returncode = returncode


def ffmpeg_exe():
    import imageio_ffmpeg
    try:
        return imageio_ffmpeg.get_ffmpeg_exe()
    except RuntimeError as exc:
        raise UserError(NO_FFMPEG) from exc


_FFMPEG_VERSIONS = {}  # (path, size, time of the program file) -> its version


def ffmpeg_version():
    """FFmpeg's version (None: there is no FFmpeg), asked once per program file. It is part of every kept piece's key, and
    now and then FFmpeg gives no answer (1 in 176, measured): an empty one is asked again, up to three times, then the
    program file's own size and time stand in for it (E-28: every part was made again, though nothing had changed)."""
    import imageio_ffmpeg
    try:
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None
    path = shutil.which(exe) or exe
    try:
        st = os.stat(path); file = (path, st.st_size, st.st_mtime)
    except OSError:
        file = (path, None, None)
    for _ in range(0 if file in _FFMPEG_VERSIONS else 3):
        try:
            got = str(imageio_ffmpeg.get_ffmpeg_version() or "").strip()
        except Exception:  # noqa: BLE001 (it did not start: asked again)
            got = ""
        if got:
            _FFMPEG_VERSIONS[file] = got; break
    return _FFMPEG_VERSIONS.get(file) or " ".join(str(v) for v in file)


def start_ffmpeg(cmd, run=False, **kw):
    """subprocess.Popen (or .run) of an FFmpeg command; a plain UserError when FFmpeg cannot be started."""
    try:
        return (subprocess.run if run else subprocess.Popen)(cmd, **kw)
    except OSError as exc:
        raise UserError(NO_FFMPEG if isinstance(exc, FileNotFoundError) else f"FFmpeg could not be started: {exc.strerror or exc}") from exc


_CANNOT_WRITE = {errno.EACCES, errno.EPERM, errno.EROFS}
_FULL = {errno.ENOSPC, errno.EFBIG} | ({errno.EDQUOT} if hasattr(errno, "EDQUOT") else set())


def plain_problem(exc, out):
    """A UserError in plain words when a movie could not be written into out's folder (no permission, a full disk, FFmpeg
    stopping); None for any other problem, which is passed on as it is."""
    folder = os.path.dirname(os.path.abspath(out))
    if isinstance(exc, OSError) and getattr(exc, "filename", None):
        folder = os.path.dirname(os.path.abspath(str(exc.filename))) or folder
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        free = None
    full = (f"The disk is full: there is no room for the movie in {folder}. Free some space or choose another folder, "
            "then make the movie again.")
    if isinstance(exc, OSError) and exc.errno in _CANNOT_WRITE:
        return UserError(f"TomoReveal is not allowed to write into {folder}. Choose another folder for the movie.")
    if isinstance(exc, OSError) and exc.errno in _FULL:
        return UserError(full)
    if isinstance(exc, EncoderError):
        why = str(exc).split(":", 1)[-1].strip()
        xfsz = getattr(signal, "SIGXFSZ", None)
        if "No space left" in why or "Disk quota" in why or (free is not None and free < 50 << 20) \
                or (xfsz is not None and exc.returncode == -xfsz):
            return UserError(full)
        if "Permission denied" in why or "Read-only file system" in why:
            return UserError(f"TomoReveal is not allowed to write into {folder}. Choose another folder for the movie.")
        return UserError("FFmpeg, the program that writes the video files, stopped " +
                         (f"with this message: {why}" if why else "without saying why. The disk may be full, or the folder "
                          "may have been removed while the movie was made."))
    return None


# Encoded and tagged as BT.709, as HD players expect (the -color_* options alone leave primaries and transfer unknown)
BT709 = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"]


def video_args(fmt="mp4", codec="h264", size="balanced", crf=None, preset="slow"):
    """FFmpeg output arguments for one format. crf overrides the size choice (H.264 / H.265 only)."""
    return _codec_args(fmt, codec, size, crf, preset) + BT709


def _codec_args(fmt, codec, size, crf, preset):
    if fmt == "mov-transparent":
        return ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16", "-vendor", "apl0"]
    if fmt == "mov-prores":
        return ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-vendor", "apl0"]
    if codec == "h265":
        q = int(crf) if crf is not None else H265_CRF.get(size, 24)
        args = ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-crf", str(q), "-preset", "medium", "-tag:v", "hvc1",
                "-x265-params", "log-level=error"]
    else:
        q = int(crf) if crf is not None else SIZES.get(size, 20)
        args = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(q), "-preset", preset]
    return args + ["-movflags", "+faststart"]


FORMATS = {  # name: (suffix added to the movie name, extension, needs alpha)
    "mp4": ("", ".mp4", False),
    "mov": ("", ".mov", False),
    "mov-transparent": ("_transparent", ".mov", True),
    "mov-prores": ("_prores", ".mov", False),
}
LAYER_FORMATS = {  # 3.6: separate transparent layer movies (layers.py), written next to the movie's own formats
    "layer-arrows": ("_arrows", ".mov", True),
    "layer-labels": ("_labels", ".mov", True),
}


def _fmt(f):
    return FORMATS.get(f) or LAYER_FORMATS[f]


def output_paths(out, formats):
    """{format: final file path} for a movie called `out` (any extension is replaced)."""
    base = os.path.splitext(out)[0]
    return {f: base + _fmt(f)[0] + _fmt(f)[1] for f in formats}


def settings_hash(spec, ds):
    """Fingerprint of what a movie shows: its settings, the data (grid, structures, voxels), the files of its models,
    clips and card pictures (size and time) and the program that draws it. An interrupted movie is continued only when
    this is the same."""
    from .pieces import files_of_movie
    files = files_of_movie(spec)
    s = json.dumps(dict(**({"files": files} if files else {}), spec=spec, shape=list(ds.shape), tomo=ds.tomo_name, keys=sorted(c["key"] for c in ds.classes.values()),
                        data=ds.fingerprint(), program=[__version__, PICTURE_VERSION]), sort_keys=True, default=str)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _partial(path, i=None):
    base, ext = os.path.splitext(path)
    return f"{base}.partial{ext}" if i is None else f"{base}.partial.{i:03d}{ext}"


def _state_path(out):
    return os.path.splitext(out)[0] + ".partial.json"


def read_partial(out):
    """The record of an interrupted movie called `out`, or None. Only chunks whose files still exist count."""
    try:
        with open(_state_path(out), encoding="utf-8") as f:
            st = json.load(f)
        paths = output_paths(out, st.get("formats", ["mp4"])); n = int(st.get("chunks_done", 0)); total = int(st.get("total", 0))
        each = int(st.get("chunk_frames", CHUNK_FRAMES))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError):  # (none, or damaged: no record)
        return None
    done = 0
    for i in range(n):
        if all(os.path.isfile(_partial(p, i)) for p in paths.values()):
            done = i + 1
        else:
            break
    st["chunks_done"] = done; st["frames_done"] = min(total, done * each)
    return st


_WRITING = weakref.WeakValueDictionary()  # {movie: its writer} of this program (a job dropped without close() leaves by itself)
OTHER_HOST_S = 600  # a movie on a shared folder that another computer writes: files this new mean it still does


def _name_key(out):
    return os.path.normcase(os.path.realpath(os.path.splitext(out)[0]))


def in_use(out):
    """Whether a movie of this name is being made now, by this program or another TomoReveal window (2026-12-24: a second
    window called it interrupted, and continuing or starting it again spoilt both movies)."""
    if _WRITING.get(_name_key(out)) is not None:
        return True
    try:
        with open(_state_path(out)) as f:
            who = json.load(f).get("who")
    except (OSError, ValueError, AttributeError):
        return False
    if not isinstance(who, dict) or who.get("pid") == os.getpid() and still_running(who):  # (ours: not in _WRITING, so ended)
        return False
    alive = still_running(who)
    if alive is None:
        folder = os.path.dirname(os.path.abspath(out)); stem = os.path.splitext(os.path.basename(out))[0]
        try:
            alive = any(time.time() - e.stat().st_mtime < OTHER_HOST_S for e in os.scandir(folder) if e.name.startswith(stem) and ".partial" in e.name)
        except OSError:
            alive = False
    return alive


def refuse_in_use(out):
    if in_use(out):
        raise UserError(f"Another TomoReveal window is making {os.path.basename(out)} (it is still being made). Wait until it "
                        "is finished, or give this movie another name.")


def save_record(out, record):
    tmp = _state_path(out) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(record, f, indent=1)
    os.replace(tmp, _state_path(out))


def frames_in(path):
    """Number of pictures in a movie file, without decoding it; None when FFmpeg can't say."""
    try:
        r = start_ffmpeg([ffmpeg_exe(), "-i", path, "-map", "0:v:0", "-c", "copy", "-f", "null", "-"], run=True, capture_output=True)
    except UserError:
        return None
    got = re.findall(rb"frame=\s*(\d+)", r.stderr)
    return int(got[-1]) if r.returncode == 0 and got else None


def missing_frames(path, want):
    """2026-12-24: why a finished file must not be called finished (a part of it was lost or replaced), or ""."""
    n = frames_in(path)
    return "" if n is None or n == want else (f"The movie came out with {n} of {want} frames, so it was not saved. Its unfinished "
                                              "files may have been changed or removed meanwhile. Press Make movie to make it again.")


def remove_partial(out, formats=None):
    """Delete every partial file of a movie (after a cancel, or before starting again)."""
    st = read_partial(out) or {}
    formats = formats or st.get("formats") or list(FORMATS) + list(LAYER_FORMATS)
    folder = os.path.dirname(os.path.abspath(out)) or "."
    for p in output_paths(out, formats).values():
        base, ext = os.path.splitext(os.path.basename(p))
        for f in os.listdir(folder):
            if f.startswith(base + ".partial") and (f.endswith(ext) or f.endswith(".txt")):
                try:
                    os.remove(os.path.join(folder, f))
                except OSError:
                    pass
    try:
        os.remove(_state_path(out))
    except OSError:
        pass


class Pipe:
    """One FFmpeg process that reads raw frames from stdin and writes one file."""

    def __init__(self, path, size, fps, args, alpha=False):
        w, h = size
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24",
               "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an", *args, path]
        self.path, self.alpha = path, alpha
        self.proc = start_ffmpeg(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        # PLAN-3.7 17.3: the frames go to FFmpeg from a thread, so the next frame is drawn meanwhile (with the graphics
        # card, handing a frame over took about 14 % of a movie's time). At most QUEUE frames wait.
        import queue
        import threading
        self._q = queue.Queue(maxsize=self.QUEUE); self._failed = None
        self._thread = threading.Thread(target=self._send, daemon=True); self._thread.start()

    QUEUE = 3

    def _send(self):
        while True:
            a = self._q.get()
            if a is None:
                return
            if self._failed is not None:
                continue
            try:
                self.proc.stdin.write(np.ascontiguousarray(a, dtype=np.uint8).tobytes())
            except (BrokenPipeError, OSError) as exc:
                self._failed = exc

    def write(self, img):
        a = img if self.alpha else img[..., :3]
        if self._failed is not None or not self._thread.is_alive():
            self._stop_thread(); self.close_quietly()
            raise EncoderError(f"the video encoder stopped: {self.error()}", self.proc.returncode)
        self._q.put(a)

    def _stop_thread(self):
        if self._thread.is_alive():
            self._q.put(None); self._thread.join()

    def close_quietly(self):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except OSError:
            pass
        self.proc.wait()

    def error(self):
        try:
            return (self.proc.stderr.read() or b"").decode(errors="replace").strip()[-400:]
        except Exception:
            return ""

    def close(self):
        self._stop_thread()  # (every frame handed over first)
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        rc = self.proc.wait()
        if self._failed is not None and rc == 0:
            raise EncoderError(f"the video encoder stopped: {self.error()}", rc)
        if rc != 0:
            raise EncoderError(f"the video encoder failed: {self.error()}", rc)

    def kill(self):
        try:
            self.proc.kill(); self.proc.wait()
        except Exception:
            pass
        try:
            while not self._q.empty():
                self._q.get_nowait()
        except Exception:  # noqa: BLE001
            pass
        if self._thread.is_alive():
            self._q.put(None); self._thread.join(timeout=5)


def new_name(path, k=1):
    """name (new).mp4, name (new 2).mp4, ...: where a new movie goes when the old one can't be replaced (3-D3)."""
    base, ext = os.path.splitext(path)
    return f"{base} (new{'' if k == 1 else ' %d' % k}){ext}"


def free_new_name(path, taken=os.path.exists):
    k = 1
    while taken(new_name(path, k)):
        k += 1
    return new_name(path, k)


def join(chunks, path):
    """Join chunk files into one without re-encoding."""
    lst = path + ".list.txt"
    with open(lst, "w", encoding="utf-8") as f:  # FFmpeg reads the list as UTF-8 (Windows would write its code page)
        for c in chunks:
            f.write("file '" + os.path.abspath(c).replace("'", "'\\''") + "'\n")
    try:
        r = start_ffmpeg([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                          "-movflags", "+faststart", path], run=True, capture_output=True)
        if r.returncode != 0:
            raise EncoderError("joining the movie parts failed: " + r.stderr.decode(errors="replace").strip()[-400:], r.returncode)
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass


def join_encoded(chunks, path, args):
    """Join chunk files by encoding them again (when a stream-copy join fails, PLAN-3.7 16)."""
    lst = path + ".list.txt"
    with open(lst, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write("file '" + os.path.abspath(c).replace("'", "'\\''") + "'\n")
    try:
        r = start_ffmpeg([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, *args, path],
                         run=True, capture_output=True)
        if r.returncode != 0:
            raise EncoderError("joining the movie parts failed: " + r.stderr.decode(errors="replace").strip()[-400:], r.returncode)
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass


class ChunkedWriter:
    """Writes the same frames to one file per format, in chunks; `close()` joins them and renames to the final names.

    formats: {format name: FFmpeg arguments}. start_chunk > 0 continues an interrupted movie (the record must match)."""

    def __init__(self, out, formats, size, fps, total, settings, chunk_frames=CHUNK_FRAMES, start_chunk=0, bg=(0, 0, 0)):
        self.out, self.formats, self.size, self.fps, self.total = out, dict(formats), tuple(size), int(fps), int(total)
        self.bg = np.asarray(bg, np.float32)  # opaque formats get frames with alpha composited over this colour
        self.chunk_frames, self.chunk, self.n_in_chunk = int(chunk_frames), int(start_chunk), 0
        self.paths = output_paths(out, self.formats)
        self.given = min(self.total, self.chunk * self.chunk_frames)  # frames that must be in the movie at the end
        self.record = dict(who=this_process(), settings=settings, total=self.total, fps=self.fps, size=list(self.size), chunk_frames=self.chunk_frames,
                           formats=list(self.formats), chunks_done=self.chunk)
        self.pipes, self.notes = None, []
        self._save_record(); _WRITING[_name_key(out)] = self

    def _save_record(self):
        save_record(self.out, self.record)

    def _open(self):
        self.pipes = {f: Pipe(_partial(p, self.chunk), self.size, self.fps, self.formats[f], alpha=_fmt(f)[2])
                      for f, p in self.paths.items()}
        self.n_in_chunk = 0

    def _close_chunk(self):
        for p in self.pipes.values():
            p.close()
        self.pipes = None; self.chunk += 1
        self.record["chunks_done"] = self.chunk; self._save_record()

    def write(self, img):
        """One frame (RGB, or RGBA when a transparent format is written) to every format. With separate layers (3.6)
        img is {"base": picture, "arrows": RGBA, "labels": RGBA}: each layer goes to its own movie."""
        if self.pipes is None:
            self._open()
        layers = img if isinstance(img, dict) else {}
        img = layers.get("base", img)
        rgb = composite(img, self.bg) if img.shape[2] == 4 else img
        for f, p in self.pipes.items():
            if f in LAYER_FORMATS:
                p.write(layers[f[len("layer-"):]])
            else:
                p.write(img if p.alpha else rgb)
        self.n_in_chunk += 1; self.given += 1
        if self.n_in_chunk >= self.chunk_frames:
            self._close_chunk()

    def close(self):
        """Finish: join the chunks of every format, then put each file in place. An old movie that can't be replaced (open
        in a player) stays, and the new one is saved next to it (new_name): self.paths holds where each format went, and
        self.notes says so. When a join fails or a format can't be saved at all, the chunks stay and it is an error."""
        if self.pipes is not None:
            self._close_chunk()
        tmps = {f: _partial(p) for f, p in self.paths.items()}
        try:
            for f, path in self.paths.items():  # one chunk is joined too (a copy): every chunk stays until all are saved
                join([_partial(path, i) for i in range(self.chunk)], tmps[f])
                why = missing_frames(tmps[f], self.given)
                if why:
                    self.chunk = 0  # (nothing to continue from: these chunks would give the same movie again)
                    raise UserError(why)
            for f in list(self.paths):
                self.paths[f] = self._put(tmps[f], self.paths[f])
        finally:
            for t in tmps.values():
                if os.path.exists(t):
                    os.remove(t)
        remove_partial(self.out, list(self.formats)); self._let_go()

    def _put(self, tmp, path):
        try:
            os.replace(tmp, path)
            return path
        except OSError:  # Windows: the old movie is open in a player
            alt = free_new_name(path)
        try:
            os.replace(tmp, alt)
        except OSError as exc:
            raise UserError(f"The new movie could not be saved as {os.path.basename(path)} or {os.path.basename(alt)} "
                            f"(is it open in another program?): {exc}") from exc
        self.notes.append(f"Could not replace {os.path.basename(path)} (is it open in another program?), so the new movie "
                          f"is saved as {os.path.basename(alt)}.")
        return alt

    def kill(self):
        """Stop at once and leave the files as they are (what a crash leaves behind; used by tests)."""
        if self.pipes is not None:
            for p in self.pipes.values():
                p.kill()
            self.pipes = None
        if self._let_go() and os.path.exists(_state_path(self.out)):
            self.record.pop("who", None)  # (nobody makes it any more: any window may continue it)
            try:
                self._save_record()
            except OSError:  # (a full disk: this window knows it, others once it closes)
                pass

    def _let_go(self):
        """The name is free again; False when it was already."""
        if _WRITING.get(_name_key(self.out)) is not self:
            return False
        del _WRITING[_name_key(self.out)]
        return True

    def abort(self):
        """Stop and delete every partial file."""
        self.kill(); remove_partial(self.out, list(self.formats))


def composite(rgba, bg):
    """An RGBA frame over a background colour (0-255), as RGB uint8."""
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    return (rgba[..., :3].astype(np.float32) * a + np.asarray(bg, np.float32) * (1 - a) + 0.5).astype(np.uint8)


def output_settings(o):
    """{format: FFmpeg arguments} from the movie's output settings: formats (list), codec, file_size; crf overrides."""
    formats = [f for f in (o.get("formats") or ["mp4"]) if f in FORMATS] or ["mp4"]
    return {f: video_args(f, o.get("codec", "h264"), o.get("file_size", "balanced"), o.get("crf")) for f in formats}


def encode_sample(frames, size, fps, args, alpha=False):
    """Bytes of a few frames encoded with these settings (for size estimates)."""
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".mov" if "prores_ks" in args else ".mp4"); os.close(fd)
    try:
        p = Pipe(path, size, fps, args, alpha=alpha)
        for f in frames:
            p.write(f if alpha else (composite(f, (0, 0, 0)) if f.shape[2] == 4 else f))
        p.close()
        return os.path.getsize(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def count_frames(path):
    """Number of video frames in a file (decodes it)."""
    import imageio_ffmpeg
    return imageio_ffmpeg.count_frames_and_secs(path)[0]
