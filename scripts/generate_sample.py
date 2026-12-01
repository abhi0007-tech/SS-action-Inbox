"""Generate the bundled OCR sample from synthetic text, without personal data."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]


def font(size, bold=False):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


image = Image.new("RGB", (1280, 680), "#f2f6f3")
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((45, 40, 1235, 635), radius=25, fill="white", outline="#d5dfd8", width=2)
draw.text((90, 85), "Project notes", fill="#244f41", font=font(42, bold=True))
draw.text((90, 155), "Team message", fill="#67786c", font=font(25))
draw.line((90, 210, 1190, 210), fill="#d5dfd8", width=2)
draw.text((90, 255), "Hi! Could you take care of these next steps?", fill="#243936", font=font(30))
draw.text((90, 345), "Please email the project update to Priya by Friday.", fill="#243936", font=font(30))
draw.text((90, 435), "Please book the project review meeting for Monday.", fill="#243936", font=font(30))
draw.text((90, 545), "Thanks!", fill="#67786c", font=font(28))
destination = root / "backend" / "samples" / "sample-tasks.png"
destination.parent.mkdir(parents=True, exist_ok=True)
image.save(destination, optimize=True)
print(f"Generated {destination.relative_to(root)} ({destination.stat().st_size} bytes)")
