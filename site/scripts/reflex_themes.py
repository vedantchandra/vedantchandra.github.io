"""Make light and dark versions of the reflex-motion movie.

    python3 site/scripts/reflex_themes.py      # needs numpy + ffmpeg

Source is site/public/assets/vreflex.mp4, the only copy of the final render (the frames
left in 06_mage/02_reflex/3dmovie are an earlier star selection). The dark
version flips lightness and keeps hue, so the diverging velocity colours still
fade to the background at zero and stand out at the extremes. Backgrounds are
pure white / pure black; site.css blends them into the page.
"""
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "site" / "public" / "assets" / "vreflex.mp4"
OUT = ROOT / "site" / "public" / "media"
N = 1080      # output size in pixels, ~3x the displayed width
WHITE = 252.  # the source's "white" decodes to 253
LIFT = 2.2    # brightens the dark version's faint points; 1 = none


def dark(x):
    y = x + 1 - x.max(-1, keepdims=True) - x.min(-1, keepdims=True)
    y = 1 - (1 - np.clip(y, 0, 1)) ** LIFT
    return np.clip((y - 0.02) / 0.98, 0, 1)  # keep codec noise out of the black


def writer(name):
    return subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{N}x{N}", "-r", "24", "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-c:v", "libx264", "-crf", "21", "-preset", "slow", "-movflags", "+faststart",
         str(OUT / name)], stdin=subprocess.PIPE)


reader = subprocess.Popen(
    ["ffmpeg", "-v", "error", "-i", str(SRC), "-vf", f"scale={N}:{N}:flags=lanczos",
     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
outs = {"mw_reflex_light.mp4": lambda x: x, "mw_reflex_dark.mp4": dark}
pipes = {name: writer(name) for name in outs}
n = 0
while len(buf := reader.stdout.read(N * N * 3)) == N * N * 3:
    x = np.clip(np.frombuffer(buf, np.uint8).reshape(N, N, 3) / WHITE, 0, 1).astype("f4")
    for name, f in outs.items():
        pipes[name].stdin.write((f(x) * 255 + 0.5).astype(np.uint8).tobytes())
    n += 1
for p in pipes.values():
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg failed")
print(n, "frames")
