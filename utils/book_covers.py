
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import textwrap


COVER_DIR = (
    Path(__file__).resolve().parent.parent
    / "static" / "images" / "books"
)

COVER_DIR.mkdir(parents=True, exist_ok=True)


COLORS = {
    "Computer Science": "#183D5D",
    "Electrical Engineering": "#244C3C",
    "Mathematics": "#643E65",
    "Physics": "#25374D",
    "Business": "#783D30",
    "General Knowledge": "#67512C"
}


def get_font(size, bold=False):

    candidates = [
        "C:/Windows/Fonts/georgiab.ttf" if bold
        else "C:/Windows/Fonts/georgia.ttf",
        "DejaVuSerif-Bold.ttf" if bold
        else "DejaVuSerif.ttf"
    ]

    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue

    return ImageFont.load_default()


def generate_cover(book_id, title, author, category):

    filename = f"book_{book_id}.png"

    color = COLORS.get(category, "#173c35")

    image = Image.new("RGB", (500, 720), color)
    draw = ImageDraw.Draw(image)

    gold = "#D7B478"
    cream = "#FFF6E5"

    draw.rectangle((0, 0, 22, 720), fill="#142722")

    draw.rectangle(
        (42, 35, 465, 685),
        outline=gold,
        width=3
    )

    draw.text(
        (65, 70),
        "LIBRALINK COLLECTION",
        font=get_font(19),
        fill=gold
    )

    draw.line((65, 120, 435, 120), fill=gold, width=2)

    font_size = 39

    if len(title) > 45:
        font_size = 30

    lines = textwrap.wrap(title, width=19)

    y = 175

    for line in lines:

        draw.text(
            (65, y),
            line,
            font=get_font(font_size, True),
            fill=cream
        )

        y += font_size + 14

    draw.ellipse(
        (180, 440, 330, 590),
        outline=gold,
        width=3
    )

    draw.line((215, 490, 255, 510), fill=gold, width=4)
    draw.line((255, 510, 295, 490), fill=gold, width=4)
    draw.line((255, 510, 255, 550), fill=gold, width=4)

    author_lines = textwrap.wrap(author, width=30)

    y = 600

    for line in author_lines:

        draw.text(
            (65, y),
            line,
            font=get_font(20),
            fill=cream
        )

        y += 25

    image.save(COVER_DIR / filename)

    return filename
