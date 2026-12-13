"""Generate a crisp multi-resolution Tomorrow Night Blue sweeping-clock app.ico."""
import math
import os
from PIL import Image, ImageDraw


def create_icon(out_path: str = "app.ico"):
    # Draw at 512x512 (2x supersampled) then export multi-size ICO
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded navy tile background
    pad = 20
    radius = 104
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(0, 31, 71, 255),
        outline=(21, 87, 171, 255),
        width=10,
    )

    cx = cy = size / 2.0
    r_ring = 166
    ring_w = 28
    box = [cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring]

    # Subtle full track
    draw.ellipse(box, outline=(0, 58, 122, 255), width=ring_w)

    # Soft wedge fill + crisp 270-degree sweeping arc (45-minute visual signature)
    pie_r = r_ring - ring_w / 2.0
    draw.pieslice([cx - pie_r, cy - pie_r, cx + pie_r, cy + pie_r], start=-90, end=180, fill=(187, 218, 255, 42))
    draw.arc(box, start=-90, end=180, fill=(187, 218, 255, 255), width=ring_w)

    # Rounded arc caps
    cap_r = ring_w / 2.0
    for deg in (-90, 180):
        rad = math.radians(deg)
        ex = cx + (r_ring - ring_w / 2.0 + 1) * math.cos(rad)
        ey = cy + (r_ring - ring_w / 2.0 + 1) * math.sin(rad)
        draw.ellipse([ex - cap_r, ey - cap_r, ex + cap_r, ey + cap_r], fill=(187, 218, 255, 255))

    # 12 crisp hour ticks
    for i in range(12):
        ang = math.radians(i * 30 - 90)
        is_card = (i % 3 == 0)
        r1 = r_ring - 32
        r2 = r1 - (22 if is_card else 12)
        col = (209, 241, 169, 255) if is_card else (140, 163, 209, 200)
        draw.line(
            [(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
             (cx + r2 * math.cos(ang), cy + r2 * math.sin(ang))],
            fill=col,
            width=8 if is_card else 4,
        )

    # Sweeping hand pointing to 9 o'clock (45 min mark)
    hand_len = r_ring - 46
    draw.line([(cx + 28, cy), (cx - hand_len, cy)], fill=(255, 255, 255, 255), width=14)
    draw.ellipse([cx - hand_len - 9, cy - 9, cx - hand_len + 9, cy + 9], fill=(209, 241, 169, 255))

    # Center hub
    draw.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=(187, 218, 255, 255))
    draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(0, 31, 71, 255))

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(out_path, format="ICO", sizes=sizes)
    print(f"Generated {os.path.abspath(out_path)}")


if __name__ == "__main__":
    create_icon("app.ico")
