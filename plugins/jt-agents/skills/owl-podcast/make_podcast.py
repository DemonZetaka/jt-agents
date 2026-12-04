"""Turn a two-host podcast script into one audio file, voiced offline by Kokoro.

The hosts are ASHFORD (British) and BENNETT (American), the same two voices
the scheduled Owl Report uses, so every episode sounds alike wherever it was
made.

How it works:
  1. Reads a script where every spoken line starts with a host, either
     "A:" / "B:" or "ASHFORD:" / "BENNETT:". Blank lines, lines starting with
     # and anything else are skipped, so the script can carry notes.
  2. Downloads the Kokoro voice model once (about 120 MB) into a cache folder
     and reuses it on later runs. Kokoro runs on the CPU, with no account and
     no online voice service.
  3. Voices each line, adds a short pause between turns, and writes one WAV.
     If ffmpeg is installed, it also makes a smaller MP3 and removes the WAV.

Usage:
  python make_podcast.py SCRIPT OUTPUT.mp3

Needs Python 3.10+ and: pip install kokoro-onnx soundfile
Rendering takes about real time: a 15-minute episode takes 10-15 minutes.
"""

import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

# Model files are fetched from the kokoro-onnx GitHub release the first time.
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = {"model": "kokoro-v1.0.int8.onnx", "voices": "voices-v1.0.bin"}
CACHE = Path.home() / ".cache" / "owl-podcast"

# Host -> (Kokoro voice, speaking speed, phoneme language). Both names and
# the single letters map to the same host.
HOSTS = {
    "ASHFORD": ("bm_george", 0.98, "en-gb"),
    "BENNETT": ("am_michael", 1.0, "en-us"),
}
ALIASES = {"A": "ASHFORD", "B": "BENNETT", "ASHFORD": "ASHFORD", "BENNETT": "BENNETT"}

# "NAME: what they say", with the name in any case.
LINE = re.compile(r"^\s*([A-Za-z]+)\s*:\s*(.+)$")
PAUSE_SECONDS = 0.35


def fetch_models():
    """Return the paths of the model and voices files, downloading any that
    are missing. A failed download stops with a message saying which file to
    fetch by hand and where to put it."""
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = {}
    for key, name in MODEL_FILES.items():
        path = CACHE / name
        if not path.exists():
            print(f"Downloading {name} (first run only)...")
            try:
                urllib.request.urlretrieve(RELEASE + name, path)
            except Exception as error:  # any network failure: explain and stop
                path.unlink(missing_ok=True)
                raise SystemExit(
                    f"Could not download {name}: {error}\n"
                    f"Download {RELEASE + name} and save it as {path}"
                )
        paths[key] = str(path)
    return paths


def parse_script(text):
    """Return (host, spoken text) pairs in speaking order. Markdown emphasis
    is stripped because the voice would read the asterisks."""
    lines = []
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            continue
        match = LINE.match(raw)
        if not match or match.group(1).upper() not in ALIASES:
            continue
        spoken = match.group(2).replace("*", "").strip()
        if spoken:
            lines.append((ALIASES[match.group(1).upper()], spoken))
    return lines


def main(script_path, output_path):
    lines = parse_script(Path(script_path).read_text(encoding="utf-8"))
    if not lines:
        raise SystemExit("No speaker lines found. Start lines with A:, B:, ASHFORD: or BENNETT:")

    models = fetch_models()
    kokoro = Kokoro(models["model"], models["voices"])

    # Voice every line, then a short silence, so turns do not run together.
    chunks, rate = [], 24000
    for number, (host, text) in enumerate(lines, start=1):
        voice, speed, lang = HOSTS[host]
        audio, rate = kokoro.create(text, voice=voice, speed=speed, lang=lang)
        chunks += [audio, np.zeros(int(rate * PAUSE_SECONDS), dtype=audio.dtype)]
        print(f"  {number}/{len(lines)} {host}")

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    episode = np.concatenate(chunks)
    wav = output.with_suffix(".wav")
    sf.write(wav, episode, rate)

    # An MP3 is about a tenth of the WAV's size. Without ffmpeg, keep the WAV.
    final = wav
    if output.suffix.lower() == ".mp3" and shutil.which("ffmpeg"):
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "96k", str(output)],
            check=True,
        )
        wav.unlink()
        final = output
    print(f"Saved {final} ({len(lines)} lines, {len(episode) / rate / 60:.1f} minutes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python make_podcast.py SCRIPT OUTPUT.mp3")
    main(sys.argv[1], sys.argv[2])
