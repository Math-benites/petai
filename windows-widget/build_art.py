"""Render the repo's pixel sprites for local use in the Windows widget."""
import os
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
loader = SourceFileLoader("petai_desktop", str(ROOT / "claudepet.pyw"))
pet = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(pet)

STATES = {
    "idle": "idle",
    "working": "typing",
    "waiting": "waiting-for-you",
    "done": "done",
    "sleep": "asleep",
}
AGENTS = {"claude": ("#ef9a77", None), "codex": ("#64b9ff", pet.CX_RECOLOR)}


def backdrop(accent):
    image = Image.new("RGB", (64, 60), "#25253b")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 41, 63, 58), fill="#303851")
    for x, y in ((6, 8), (16, 6), (34, 10), (47, 6), (54, 15), (58, 5)):
        draw.point((x, y), fill="#9193ad")
    for x, top, width in ((0, 36, 8), (10, 42, 8), (19, 48, 6), (45, 40, 8), (55, 33, 9)):
        draw.rectangle((x, top, x + width - 1, 56), fill="#15192d")
        for y in range(top + 4, 55, 6):
            draw.point((x + 2, y), fill=accent)
            draw.point((x + 5, y + 2), fill="#77718d")
    draw.rectangle((0, 56, 63, 59), fill="#15192d")
    draw.line((0, 56, 63, 56), fill="#545669")
    return image


def render(sprite, accent, flip):
    frames, delays = [], []
    for index, (start, visible) in enumerate(sprite.timeline):
        stop = sprite.timeline[index + 1][0] if index + 1 < len(sprite.timeline) else 100
        if stop <= start or not visible:
            continue
        image = backdrop(accent)
        draw = ImageDraw.Draw(image)
        scale = min(60 / sprite.vw, 53 / sprite.vh)
        left = (64 - sprite.vw * scale) / 2
        top = 55 - sprite.vh * scale
        for frame in sorted(visible):
            for x, y, width, height, color in sprite.frames[frame]:
                x -= sprite.vx
                y -= sprite.vy
                if flip:
                    x = sprite.vw - x - width
                x0, x1 = round(left + x * scale), round(left + (x + width) * scale)
                y0, y1 = round(top + y * scale), round(top + (y + height) * scale)
                if x1 > x0 and y1 > y0:
                    draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=color)
        frames.append(image)
        delays.append(max(20, round((stop - start) * sprite.duration) * 10))
    return frames, delays


def preview(path, portraits):
    image = Image.new("RGB", (300, 180), "#24222a")
    draw = ImageDraw.Draw(image)
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    heading = ImageFont.truetype(str(fonts / "segoeuib.ttf"), 17)
    body = ImageFont.truetype(str(fonts / "segoeui.ttf"), 13)
    for y, (agent, name, status, usage) in zip(
        (18, 100), (("claude", "Claude Code", "Trabalhando", (12, 64)), ("codex", "Codex", "Concluído", (8, 21)))
    ):
        accent, _ = AGENTS[agent]
        image.paste(portraits[agent], (15, y))
        draw.text((91, y), name, font=heading, fill="#fff5f0")
        draw.text((91, y + 22), status, font=body, fill=accent)
        for x, label, value in zip((91, 190), ("5h", "7d"), usage):
            draw.text((x, y + 40), f"{label}  {value}%", font=body, fill="#e0d9e4")
            draw.rectangle((x, y + 58, x + 80, y + 61), fill="#504859")
            draw.rectangle((x, y + 58, x + round(80 * value / 100), y + 61), fill=accent)
    image.save(path)


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    portraits = {}
    for agent, (accent, recolor) in AGENTS.items():
        for state, source in STATES.items():
            frames, delays = render(pet.Sprite(pet.ASSETS / f"{source}.svg", recolor), accent, agent == "codex")
            if (agent, state) in (("claude", "working"), ("codex", "done")):
                portraits[agent] = frames[0]
            stem = output / f"{agent}-{state}"
            frames[0].save(stem.with_suffix(".png"), optimize=True)
            frames[0].save(stem.with_suffix(".gif"), save_all=True, append_images=frames[1:],
                           duration=delays, loop=0, optimize=True)
    preview(output / "Preview.png", portraits)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
