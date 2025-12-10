import os
import json
import base64
import argparse
import img2pdf
from io import BytesIO
from typing import List

from openai import OpenAI
from themes import THEMES
from PIL import Image

# CONFIG
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
MEDIA_DIR = os.path.join(ROOT, "media")
PRODUCTS_JSON = os.path.join(DATA_DIR, "products.json")

PRICE_CENTS = 500  # $5 per book

# OpenAI Client (API key must be set in environment)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(MEDIA_DIR, exist_ok=True)
    if not os.path.exists(PRODUCTS_JSON):
        with open(PRODUCTS_JSON, "w") as f:
            json.dump([], f)


def load_products():
    if not os.path.exists(PRODUCTS_JSON):
        return []
    with open(PRODUCTS_JSON, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []


def save_products(products):
    with open(PRODUCTS_JSON, "w") as f:
        json.dump(products, f, indent=2)


def slugify(text: str) -> str:
    return "".join(c.lower() if c.isalnum() else "_" for c in text).strip("_")


def gen_image(prompt: str, size: str = "1024x1024") -> Image.Image:
    """Generate a clean black & white line-art image."""
    print(f"   [IMG] {prompt[:60]}...")
    resp = client.images.generate(
        model="gpt-image-1",
        prompt=prompt,
        size=size,
        n=1
    )
    b64 = resp.data[0].b64_json
    img_bytes = base64.b64decode(b64)
    img = Image.open(BytesIO(img_bytes)).convert("L")

    # Convert to strong black/white outlines
    img = img.point(lambda p: 0 if p < 200 else 255, mode="1").convert("L")
    return img


def gen_text(prompt: str) -> str:
    resp = client.chat.completions.create(
        model="gpt-5.1",
        messages=[{"role": "user", "content": prompt}]
    )
    return resp.choices[0].message.content


def build_book(theme: str, index: int, page_count: int) -> dict:
    """Build 1 book with N pages, cover, PDF, ZIP."""
    book_id = f"book_{index+1:02d}_{slugify(theme)[:40]}"
    book_dir = os.path.join(MEDIA_DIR, book_id)
    os.makedirs(book_dir, exist_ok=True)

    print(f"\n>>> Building book {index+1} ({page_count} pages): {theme}")

    pages: List[str] = []

    # Generate pages
    for i in range(page_count):
        page_prompt = (
            f"Ultra detailed black-and-white line-art coloring page. "
            f"Clean outlines only, high contrast, no gray shading. "
            f"Theme: {theme}. No text."
        )
        img = gen_image(page_prompt)
        page_path = os.path.join(book_dir, f"page_{i+1:02d}.png")
        img.save(page_path)
        pages.append(page_path)

    # Cover
    cover_prompt = (
        f"Cover art for an adult coloring book titled 'InfernoBooks: {theme}'. "
        f"Dark aesthetic, high detail, eye-catching, bold composition."
    )
    cover_img = gen_image(cover_prompt)
    cover_path = os.path.join(book_dir, "cover.png")
    cover_img.save(cover_path)

    # PDF
    pdf_path = os.path.join(book_dir, f"{book_id}.pdf")
    with open(pdf_path, "wb") as f_pdf:
        f_pdf.write(img2pdf.convert(pages))

    # ZIP (pdf + cover)
    import zipfile
    zip_path = os.path.join(book_dir, f"{book_id}.zip")
    with zipfile.ZipFile(zip_path, "w") as z:
        z.write(pdf_path, arcname=f"{book_id}.pdf")
        z.write(cover_path, arcname="cover.png")

    # Description
    desc_prompt = (
        f"Write a premium sales description for a {page_count}-page adult coloring book "
        f"with the theme: {theme}. Focus on mood, detail, stress relief, and why it's "
        f"a perfect artistic escape. No mention of AI or automation."
    )
    description = gen_text(desc_prompt)

    # Product dictionary for database
    product = {
        "id": book_id,
        "title": f"InfernoBooks: {theme}",
        "price_cents": PRICE_CENTS,
        "description": description,
        "cover_image": f"/media/{book_id}/cover.png",
        "pdf_file": f"/media/{book_id}/{book_id}.pdf",
        "zip_file": f"/media/{book_id}/{book_id}.zip"
    }
    return product


def main():
    # Parse CLI arguments
    parser = argparse.ArgumentParser(description="InfernoBooks batch generator")
    parser.add_argument(
        "--pages",
        type=int,
        default=40,
        help="Number of pages per book (default=40)"
    )
    args = parser.parse_args()
    page_count = args.pages

    ensure_dirs()
    products = load_products()

    print(f"\n>>> Generating {page_count} pages per book...\n")

    # Limit to 10 themes per run
    for idx, theme in enumerate(THEMES[:10]):
        product = build_book(theme, idx, page_count)

        # Replace if same ID already exists
        products = [p for p in products if p["id"] != product["id"]]
        products.append(product)

        save_products(products)
        print(f"✔ Added: {product['title']}")

    print("\n>>> DONE — products written to data/products.json\n")


if __name__ == "__main__":
    main()

