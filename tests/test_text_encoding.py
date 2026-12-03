"""Text files that other programs read are written as UTF-8 whatever the system's default is (3.6.2).

On Windows Python writes text in the system's code page (cp1252 and others) unless told otherwise. FFmpeg reads its list
of movie pieces as UTF-8, so a movie of more than one piece (over 300 frames) in a folder such as "Données" or "µm" failed
when the pieces were joined. Linux defaults to UTF-8, so the test gives the encoder Windows' default instead."""
import builtins
import os
import subprocess

from tomoreveal import encode


def test_pieces_join_in_a_folder_with_letters_beyond_ascii(tmp_path, monkeypatch):
    def windows_open(file, mode="r", *a, encoding=None, **k):  # as on Windows: text in the code page unless told
        if "b" not in mode and encoding is None:
            encoding = "cp1252"
        return builtins.open(file, mode, *a, encoding=encoding, **k)
    monkeypatch.setattr(encode, "open", windows_open, raising=False)
    folder = tmp_path / "Données µm"; folder.mkdir()
    chunks = []
    for i in range(2):
        c = str(folder / f"piece {i}.mp4"); chunks.append(c)
        subprocess.run([encode.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=64x64:rate=10:duration=0.5", "-pix_fmt", "yuv420p", c], check=True)
    out = str(folder / "movie.mp4")
    encode.join(chunks, out)
    assert os.path.getsize(out) > 0 and not os.path.exists(out + ".list.txt")
