"""Cut the slides, the recorded UI clips and the narration into a five-minute MP4.

Run order: narrate.py, render_slides.py, record_ui.py, cut_clips.py, assemble.py.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path("/raid/hayden_all/findpaper/report/video")
FRAMES = ROOT / "frames"
AUDIO = ROOT / "audio"
BUILD = ROOT / "build"
OUT = Path("/raid/hayden_all/findpaper/report/demo.mp4")

# Fractions split one narration clip across several shots.
# Holds are silent seconds on one shot. Gaps are silent beats between sections.
# "live_*" and "abs_*" are pieces of the recorded UI clips (see cut_clips.py).
STORY = [
    ("intro", [("s01", 0.40), ("s02", 0.60)]),
    ("gap", 0.4),
    ("p1a", [("s03", 0.46), ("s04", 0.54)]),
    ("gap", 0.4),
    ("p1b", [("s05", 0.55), ("s06", 0.45)]),
    ("gap", 0.4),
    ("p1c", [("s07", 1)]),
    ("gap", 0.4),
    ("p2a", [("s08", 0.48), ("live_a", 0.52)]),
    ("hold", "live_b", 3.5),
    ("p2b", [("live_c", 1)]),
    ("hold", "live_c_tail", 1.0),
    ("gap", 0.4),
    ("p2c", [("s11", 1)]),
    ("gap", 0.4),
    ("p3a", [("abs_a", 1)]),
    ("hold", "abs_tail", 2.0),
    ("p3b", [("s12", 1)]),
    ("gap", 0.4),
    ("p3c", [("s13", 1)]),
    ("gap", 0.4),
    ("close", [("s14", 1)]),
    ("hold", "s14", 2.8),
]

Shot = tuple[Path, float, float | None]  # file, seconds, start offset (clips only)


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    durations = json.loads((AUDIO / "durations.json").read_text())
    starts = json.loads((BUILD / "clips.json").read_text())
    live, abs_ = BUILD / "clip_live.mp4", BUILD / "clip_abs.mp4"
    where = {
        "live_a": (live, starts["live"]["a"]),
        "live_b": (live, starts["live"]["b"]),
        "live_c": (live, starts["live"]["c"]),
        "live_c_tail": (live, starts["live"]["c"] + durations["p2b"]),
        "abs_a": (abs_, starts["abs"]["a"]),
        "abs_tail": (abs_, starts["abs"]["a"] + durations["p3a"]),
    }

    def shot(name: str, dur: float) -> Shot:
        if name in where:
            path, ss = where[name]
            return (path, dur, ss)
        return (FRAMES / f"{name}.png", dur, None)

    shots: list[Shot] = []
    pieces: list[tuple[str, float | Path]] = []
    for item in STORY:
        kind = item[0]
        if kind == "gap":
            # Keep the previous shot up through the breath.
            path, dur, ss = shots[-1]
            shots[-1] = (path, dur + float(item[1]), ss)
            pieces.append(("silence", float(item[1])))
        elif kind == "hold":
            _, name, dur = item
            shots.append(shot(name, float(dur)))
            pieces.append(("silence", float(dur)))
        else:
            total = durations[kind]
            wsum = sum(w for _, w in item[1])
            for name, w in item[1]:
                shots.append(shot(name, total * w / wsum))
            pieces.append(("audio", AUDIO / f"{kind}.mp3"))

    # Slide offsets inside a clip must stay contiguous: a hold continues where its narration ended.
    # Encode one video segment per shot so the concat duration matches the audio.
    seg_list = BUILD / "vlist.txt"
    lines = []
    vf = ("scale=1920:1080:force_original_aspect_ratio=decrease,"
          "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0xF8FAFC,fps=30,format=yuv420p")
    enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30"]
    for i, (path, dur, ss) in enumerate(shots):
        seg = BUILD / f"seg_{i:03d}.mp4"
        if ss is None:
            src = ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(path)]
        else:
            src = ["-ss", f"{ss:.3f}", "-t", f"{dur:.3f}", "-i", str(path)]
        run(["ffmpeg", "-y", "-v", "error", *src, "-vf", vf, *enc, str(seg)])
        lines.append(f"file '{seg}'\n")
        print(f"seg {i:02d} {dur:6.2f}s  {path.name}" + ("" if ss is None else f" @{ss:.2f}"), flush=True)
    seg_list.write_text("".join(lines))

    audio_cmd = ["ffmpeg", "-y", "-v", "error"]
    filters = []
    labels = []
    for i, (kind, payload) in enumerate(pieces):
        if kind == "silence":
            audio_cmd += ["-f", "lavfi", "-t", f"{payload:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        else:
            audio_cmd += ["-i", str(payload)]
        filters.append(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{i}]")
        labels.append(f"[a{i}]")
    n = len(pieces)
    graph = ";".join(filters) + ";" + "".join(labels) + f"concat=n={n}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[a]"
    voice = BUILD / "voice.m4a"
    audio_cmd += ["-filter_complex", graph, "-map", "[a]", "-c:a", "aac", "-b:a", "160k", str(voice)]
    run(audio_cmd)

    run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(seg_list), "-i", str(voice),
        "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(OUT),
    ])
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT)],
        text=True,
    ).strip()
    print("wrote", OUT, "duration", probe, flush=True)


if __name__ == "__main__":
    main()
