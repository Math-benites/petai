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
    image = Image.new("RGB", (300, 116), "#24222a")
    draw = ImageDraw.Draw(image)
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    heading = ImageFont.truetype(str(fonts / "segoeuib.ttf"), 15)
    body = ImageFont.truetype(str(fonts / "segoeui.ttf"), 12)
    for x, (agent, name, status, usage) in zip(
        (16, 156), (("claude", "Claude Code", "Trabalhando", (12, 64)), ("codex", "Codex", "Concluído", (8, 21)))
    ):
        accent, _ = AGENTS[agent]
        image.paste(portraits[agent].resize((40, 38), Image.Resampling.NEAREST), (x, 9))
        draw.text((x, 50), name, font=heading, fill="#fff5f0")
        draw.text((x, 69), status, font=body, fill=accent)
        for left, label, value in zip((x, x + 55), ("5h", "7d"), usage):
            draw.text((left, 85), f"{label}  {value}%", font=body, fill="#e0d9e4")
            draw.rectangle((left, 102, left + 40, 104), fill="#504859")
            draw.rectangle((left, 102, left + round(40 * value / 100), 104), fill=accent)
        featured = Image.new("RGB", (300, 116), "#24222a")
        featured.paste(portraits[agent].resize((80, 75), Image.Resampling.NEAREST), (16, 20))
        card = ImageDraw.Draw(featured)
        card.text((113, 22), name, font=heading, fill="#fff5f0")
        card.text((113, 47), status, font=body, fill=accent)
        for left, label, value, reset in zip((113, 198), ("5h", "7d"), usage, ("22:20", "sex. 17:00")):
            card.text((left, 67), f"{label}  {value}%", font=body, fill="#e0d9e4")
            card.rectangle((left, 86, left + 48, 89), fill="#504859")
            card.rectangle((left, 86, left + round(48 * value / 100), 89), fill=accent)
            card.text((left, 92), f"Renova {reset}", font=body, fill="#c7becd")
        featured.save(path.with_name(f"{agent.title()}Preview.png"))
        icon = Image.new("RGBA", (44, 44))
        icon.paste(portraits[agent].resize((44, 41), Image.Resampling.NEAREST), (0, 1))
        icon.save(path.with_name(f"{agent.title()}Icon.png"))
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
