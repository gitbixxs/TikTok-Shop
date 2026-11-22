import argparse
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageDraw, ImageOps


PRODUCT_ID = "1729519377955920876"
SOURCE_URL = "https://shop.tiktok.com/de/pdp/" + PRODUCT_ID
CDN_HOST = "p16-oec-eu-common-no.tiktokcdn-eu.com"
MAX_BYTES = 8 * 1024 * 1024


def extract_product(payload):
    runs = payload["data"]["resultData"]["runData"]["Fetch Exact DE Product"]
    products = [item["json"] for run in runs for output in run["data"]["main"] for item in output]
    if len(products) != 1:
        raise ValueError("Expected exactly one product record")
    product = products[0]
    if str(product.get("productId")) != PRODUCT_ID or product.get("saleRegion") != "DE":
        raise ValueError("Product identity or German market mismatch")
    if product.get("source", {}).get("ref") != SOURCE_URL:
        raise ValueError("Exact listing source mismatch")
    return product


def image_identity(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != CDN_HOST or parts.port not in (None, 443) or parts.username or parts.password:
        raise ValueError("Unexpected image origin")
    if not parts.path.startswith("/tos-no1a-i-t5fjg24jzw-no/"):
        raise ValueError("Unexpected image source path")
    return parts.path.split("~", 1)[0]


def prepare_candidates(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("product_id") != PRODUCT_ID or manifest.get("source_url") != SOURCE_URL:
        raise ValueError("Candidate product provenance mismatch")
    candidates = []
    for filename, box in [("image_09.webp", (0, 95, 800, 800)), ("image_08.webp", (0, 175, 800, 800))]:
        record = next(item for item in manifest["images"] if item["file"] == filename)
        data = (directory / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("Source image hash mismatch")
        with Image.open(io.BytesIO(data)) as source:
            if source.size != (800, 800):
                raise ValueError("Unexpected crop source dimensions")
            candidate = source.crop(box)
            target = directory / (Path(filename).stem + "_candidate.png")
            with target.open("xb") as output:
                candidate.save(output, format="PNG")
        candidates.append({"source_file": filename, "source_url": record["url"], "source_sha256": record["sha256"],
                           "file": target.name, "crop_box": box, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                           "human_review": "pending", "production_approved": False})
    with (directory / "candidates.json").open("x", encoding="utf-8") as output:
        json.dump({"product_id": PRODUCT_ID, "source_url": SOURCE_URL, "candidates": candidates}, output, ensure_ascii=False, indent=2)
    print(json.dumps({"candidate_count": len(candidates), "production_approved": False}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-json", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--prepare-candidates", type=Path)
    args = parser.parse_args()
    if args.prepare_candidates:
        prepare_candidates(args.prepare_candidates)
        return
    if not args.execution_json or not args.output_dir:
        parser.error("--execution-json and --output-dir are required for download")
    product = extract_product(json.loads(args.execution_json.read_text(encoding="utf-8-sig")))
    urls = product.get("images", [])
    if not isinstance(urls, list) or not 2 <= len(urls) <= 20:
        raise ValueError("Expected a bounded product gallery")
    sources = {}
    for url in urls:
        sources.setdefault(image_identity(url), url)
    args.output_dir.mkdir(exist_ok=False)
    records, thumbs, hashes = [], [], {}
    session = requests.Session()
    session.trust_env = False
    for index, (identity, url) in enumerate(sources.items(), 1):
        with session.get(url, timeout=(10, 30), stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Image redirects are not accepted")
            chunks, size = [], 0
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("Image exceeds byte limit")
                chunks.append(chunk)
        data = b"".join(chunks)
        with Image.open(io.BytesIO(data)) as source:
            if source.width * source.height > 20_000_000:
                raise ValueError("Image exceeds pixel limit")
            image = source.convert("RGB")
            pixels = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
            filename = f"image_{index:02d}.webp"
            duplicate_of = hashes.get(pixels)
            if duplicate_of is None:
                with (args.output_dir / filename).open("xb") as output:
                    output.write(data)
                hashes[pixels] = filename
                thumb = ImageOps.contain(image, (380, 380))
                tile = Image.new("RGB", (400, 420), "white")
                tile.paste(thumb, ((400 - thumb.width) // 2, 25 + (380 - thumb.height) // 2))
                ImageDraw.Draw(tile).text((10, 5), f"Image {index:02d} | {image.width}x{image.height}", fill="black")
                thumbs.append(tile)
            records.append({"url": url, "source_identity": identity, "file": duplicate_of or filename,
                            "duplicate_of": duplicate_of, "bytes": len(data), "width": image.width,
                            "height": image.height, "sha256": hashlib.sha256(data).hexdigest(), "pixel_sha256": pixels})
    sheet = Image.new("RGB", (1200, 420 * ((len(thumbs) + 2) // 3)), "#dddddd")
    for index, tile in enumerate(thumbs):
        sheet.paste(tile, ((index % 3) * 400, (index // 3) * 420))
    sheet.save(args.output_dir / "contact_sheet.jpg", quality=92)
    manifest = {"product_id": PRODUCT_ID, "source_url": SOURCE_URL, "actor": "memo23/tiktok-shop-scraper",
                "execution_id": payload_execution_id(args.execution_json), "scraped_at": product.get("scrapedAt"),
                "title": product.get("title"), "region": product["saleRegion"], "specifications": product.get("specifications"),
                "skus": product.get("skus"), "variant_options": product.get("variantOptions"),
                "human_review": "pending", "rights_review": "pending", "production_approved": False,
                "original_product_data": product, "images": records, "unique_pixel_images": len(hashes)}
    with (args.output_dir / "manifest.json").open("x", encoding="utf-8") as output:
        json.dump(manifest, output, ensure_ascii=False, indent=2)
    print(json.dumps({"product_id": PRODUCT_ID, "image_count": len(records), "unique_pixel_images": len(hashes),
                      "output_dir": str(args.output_dir), "production_approved": False}))


def payload_execution_id(path):
    return json.loads(path.read_text(encoding="utf-8-sig")).get("execution", {}).get("id")


if __name__ == "__main__":
    main()
