"""Turn a two-host podcast script into one MP3 file, using Microsoft's
online neural voices through the free `edge-tts` package.

How it works:
  1. Reads a script file where every spoken line starts with a host's name,
     e.g. "ALDEN: Welcome back." Blank lines and lines starting with # are
     skipped, so the script can carry notes.
  2. Sends each line to the voice assigned to that host and saves the audio
     as a numbered MP3 clip in a temporary folder.
  3. Joins the clips, in order, into a single MP3. The clips share one format
     (24 kHz mono MP3 from edge-tts), so their bytes can be joined directly
     without re-encoding; players treat the result as one continuous file.

Usage:
  python make_podcast.py SCRIPT.md OUTPUT.mp3

Needs Python 3.9+ and `pip install edge-tts`, plus an internet connection,
because the voices are generated on Microsoft's servers.
"""

import asyncio
import re
import sys
import tempfile
from pathlib import Path

import edge_tts

# Each host gets an adult male US voice. If Microsoft retires a voice, the
# fallbacks are tried in order, so the episode still gets made.
VOICES = {
    "ALDEN": ["en-US-AndrewNeural", "en-US-ChristopherNeural"],
    "MARCUS": ["en-US-BrianNeural", "en-US-GuyNeural"],
}

# A speaker line looks like "NAME: what they say". The name must be one of
# the keys in VOICES, written in capitals.
LINE_PATTERN = re.compile(r"^\s*([A-Z]+)\s*:\s*(.+)$")


def parse_script(text):
    """Return a list of (host, sentence) pairs, in speaking order.

    Lines that are blank, start with # (notes and headings), or do not begin
    with a known host name are skipped, so stage directions never get read
    aloud.
    """
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        match = LINE_PATTERN.match(raw)
        if match and match.group(1) in VOICES:
            # Strip markdown emphasis, which the voices would read literally.
            spoken = match.group(2).replace("**", "").replace("*", "").strip()
            if spoken:
                lines.append((match.group(1), spoken))
    return lines


async def speak(text, voices, path):
    """Save `text` spoken in the first voice in `voices` that works.

    Each voice is tried in turn. Any error (an unknown voice, a dropped
    connection) moves on to the next one; if every voice fails, the last
    error is raised so the caller sees what went wrong.
    """
    last_error = None
    for voice in voices:
        try:
            # The +5% rate keeps a two-person talk feeling conversational
            # rather than read out.
            await edge_tts.Communicate(text, voice, rate="+5%").save(str(path))
            if path.exists() and path.stat().st_size > 0:
                return
        except Exception as error:  # noqa: BLE001 - any failure means "try the next voice"
            last_error = error
    raise RuntimeError(f"No voice could speak this line: {text[:60]!r}") from last_error


async def build(script_path, output_path):
    lines = parse_script(Path(script_path).read_text(encoding="utf-8"))
    if not lines:
        raise SystemExit("No speaker lines found. Lines must start with ALDEN: or MARCUS:")

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    # Clips go in a temporary folder that is deleted afterwards, so only the
    # finished episode is left on disk.
    with tempfile.TemporaryDirectory() as tmp:
        clips = []
        for number, (host, text) in enumerate(lines, start=1):
            clip = Path(tmp) / f"{number:04d}.mp3"
            await speak(text, VOICES[host], clip)
            clips.append(clip)
            print(f"  {number}/{len(lines)} {host}")

        # Join the clips by appending their bytes in order (see the note at
        # the top of this file for why this is safe here).
        with output.open("wb") as episode:
            for clip in clips:
                episode.write(clip.read_bytes())

    # Rough running time: edge-tts writes 48 kbit/s audio, i.e. 6,000 bytes
    # per second.
    minutes = output.stat().st_size / 6000 / 60
    print(f"Saved {output} ({len(lines)} lines, about {minutes:.1f} minutes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python make_podcast.py SCRIPT.md OUTPUT.mp3")
    asyncio.run(build(sys.argv[1], sys.argv[2]))
