#!/usr/bin/env python3
"""Measures the game files: lengths, peaks, clipping, loudness, loop seams.
Exit code 1 on a failure. `python3 scripts/audio/check.py DIR`."""
import pathlib
import re
import subprocess
import sys

import numpy as np

from compose import PAD, SR

# v2 files (05-son/v2): 64 bars of music, one length per ambience, as in Audio.swift.
N = 6_144_000
LOOPS = {"wind": 896_000, "stream": 832_000, "fire": 736_000, "crickets": 864_000, "leaves": 800_000}


def read(path, channels):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", str(channels), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, channels)


def db(x):
    return 20 * np.log10(max(float(x), 1e-9))


def lufs(a):
    log = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", str(a.shape[1]), "-i", "-",
                          "-af", "ebur128", "-f", "null", "-"], input=a.astype("<f4").tobytes(), capture_output=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log.decode())[-1])


def main(folder):
    failed, total, loudest, peaks = [], 0, 0, []
    for path in sorted(folder.glob("*.m4a")):
        kind = path.name.split("_")[0]
        a = read(path, 2 if kind == "mus" else 1)
        total += path.stat().st_size
        peak = np.abs(a).max()
        peaks.append(db(peak))
        if peak >= 10 ** (-1 / 20):
            failed.append(f"{path.name}: peak {db(peak):.1f} dBFS")
        if kind in ("mus", "amb"):
            frames = N if kind == "mus" else LOOPS[path.stem.split("_")[1]]
            if len(a) < PAD + frames:
                failed.append(f"{path.name}: too short")
                continue
            w = a[PAD:PAD + frames]
            # The jump from the last sample to the first, against the usual jumps.
            jumps = np.abs(np.diff(w, axis=0)).max(1)
            seam, usual = np.abs(w[0] - w[-1]).max(), np.percentile(jumps, 99.9)
            print(f"{path.stem}: {frames / SR:.0f} s, peak {db(peak):.1f}, {lufs(w):.1f} LUFS, "
                  f"seam {seam:.4f} / p99.9 {usual:.4f}")
            if seam > max(usual, 0.002):
                failed.append(f"{path.name}: seam")
            if kind == "mus":
                # Equal-power crossfades: the loudest it gets is two themes at 0.71.
                loudest = max(loudest, np.abs(w).max() * 2 ** 0.5)
    print(f"two themes mid-crossfade, app gain 0.9: peak under {db(loudest * 0.9):.1f} dBFS")
    print(f"{len(peaks)} files, {total / 1e6:.2f} MB, highest peak {max(peaks):.1f} dBFS")
    print("\n".join("FAIL " + f for f in failed) or "OK")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(sys.argv[1])))
