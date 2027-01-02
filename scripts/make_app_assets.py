#!/usr/bin/env python3
"""Asset catalog of the app (icon) from the engine's own renders.

usage: make_app_assets.py <directory with icon.png>
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # the macOS runner's python3: sips, which comes with macOS
    Image = None

CATALOG = Path(__file__).resolve().parent.parent / "app/Generated/Assets.xcassets"
INFO = {"author": "xcode", "version": 1}


def write(folder, images):
    folder.mkdir(parents=True, exist_ok=True)
    content = {"info": INFO} | ({"images": images} if images else {})
    (folder / "Contents.json").write_text(json.dumps(content, indent=1))


source = Path(sys.argv[1])
write(CATALOG, None)
# Explicit sizes: with the single "universal" 1024 entry and device families 1
# and 2, actool put the 1024 bitmap twice in Assets.car (2.4 MB each).
ICONS = {"iphone": {20: (2, 3), 29: (2, 3), 40: (2, 3), 60: (2, 3)},
         "ipad": {20: (1, 2), 29: (1, 2), 40: (1, 2), 76: (1, 2), 83.5: (2,)}}
(CATALOG / "AppIcon.appiconset").mkdir(parents=True, exist_ok=True)
icon = Image and Image.open(source / "icon.png")


def resize(pixels, out):
    if icon:
        icon.resize((pixels, pixels), Image.LANCZOS).save(out)
    else:
        subprocess.run(["sips", "-z", str(pixels), str(pixels), str(source / "icon.png"), "--out", str(out)],
                       check=True, stdout=subprocess.DEVNULL)


entries = [{"filename": "icon.png", "idiom": "ios-marketing", "size": "1024x1024", "scale": "1x"}]
for idiom, sizes in ICONS.items():
    for points, scales in sizes.items():
        for scale in scales:
            pixels = round(points * scale)
            name = f"icon-{pixels}.png"
            resize(pixels, CATALOG / "AppIcon.appiconset" / name)
            entries.append({"filename": name, "idiom": idiom, "size": f"{points}x{points}", "scale": f"{scale}x"})
write(CATALOG / "AppIcon.appiconset", entries)
shutil.copy(source / "icon.png", CATALOG / "AppIcon.appiconset/icon.png")
