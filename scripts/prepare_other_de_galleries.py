import hashlib
import io
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageDraw, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/gallery_release_20261122/other_de"
EXECUTION = Path("C:/Users/ADMINI~1/AppData/Local/Temp/devin.exe-overflows/1ae9aa17/content.txt")
PRODUCTS = Path("C:/Users/ADMINI~1/AppData/Local/Temp/devin.exe-overflows/13b65588/content.txt")


def download(task):
    index, url, directory = task
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.port not in (None, 443) or parts.username or parts.password or not re.fullmatch(r"p\d+-[a-z0-9-]+\.(?:tiktokcdn-eu\.com|tiktokcdn\.com|ttcdn-us\.com)", parts.hostname or "") or not parts.path.startswith("/tos-"):
        raise ValueError("Unexpected gallery CDN")
    path = directory / f"image_{index:02}.webp"
    if path.exists():
        data = path.read_bytes()
    else:
        session = requests.Session()
        session.trust_env = False
        chunks, size = [], 0
        with session.get(url, timeout=(10, 30), stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Redirects not accepted")
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > 8 * 1024 * 1024:
                    raise ValueError("Gallery image exceeds byte cap")
                chunks.append(chunk)
        data = b"".join(chunks)
        with path.open("xb") as output:
            output.write(data)
    with Image.open(io.BytesIO(data)) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Gallery image exceeds pixel cap")
        picture = source.convert("RGB")
    record = {"index": index, "file": path.name, "url": url, "sha256": hashlib.sha256(data).hexdigest(), "pixel_sha256": hashlib.sha256(picture.tobytes()).hexdigest(), "size": picture.size}
    return record, ImageOps.contain(picture, (350, 350))


def main():
    products = json.loads(PRODUCTS.read_text(encoding="utf-8"))["rows"]
    expected = {re.search(r"/(\d{10,})", p["tiktok_shop_url"])[1]: p for p in products}
    payload = json.loads(EXECUTION.read_text(encoding="utf-8"))
    runs = payload["data"]["resultData"]["runData"]["Fetch Exact Approved DE Galleries"]
    results = [item["json"] for run in runs for branch in run["data"]["main"] for item in branch]
    OUT.mkdir(exist_ok=True)
    for product in results:
        product_id = str(product["productId"])
        source_url = "https://shop.tiktok.com/de/pdp/" + product_id
        if product_id not in expected or product.get("saleRegion") != "DE" or product.get("source", {}).get("ref") != source_url:
            raise ValueError("Exact DE listing mismatch")
        directory = OUT / product_id
        directory.mkdir(exist_ok=True)
        if (directory / "manifest.json").exists():
            print(json.dumps({"product_id": product_id, "status": "already_downloaded"}))
            continue
        unique = {}
        for index, url in enumerate(product.get("images", [])[:20], 1):
            identity = urlsplit(url).path.split("~", 1)[0]
            unique.setdefault(identity, (index, url, directory))
        with ThreadPoolExecutor(max_workers=4) as pool:
            downloaded = list(pool.map(download, unique.values()))
        records, seen = [], {}
        sheet = Image.new("RGB", (1080, math.ceil(len(downloaded) / 3) * 390), "white")
        draw = ImageDraw.Draw(sheet)
        for position, (record, thumbnail) in enumerate(downloaded):
            prior = seen.get(record["pixel_sha256"])
            if prior:
                record["duplicate_of"] = prior
            else:
                seen[record["pixel_sha256"]] = record["file"]
            records.append(record)
            x, y = position % 3 * 360, position // 3 * 390
            sheet.paste(thumbnail, (x + (360 - thumbnail.width) // 2, y + 35 + (350 - thumbnail.height) // 2))
            draw.text((x + 10, y + 8), record["file"] + (" DUPLICATE" if prior else ""), fill="black")
        sheet.save(directory / "contact_sheet.jpg", quality=92)
        manifest = {"product_id": product_id, "product_key": expected[product_id]["product_key"], "source_url": source_url, "product": product, "images": records, "human_review": "pending"}
        with (directory / "manifest.json").open("x", encoding="utf-8") as output:
            json.dump(manifest, output, ensure_ascii=False, indent=2)
        print(json.dumps({"product_id": product_id, "images": len(records), "unique_pixels": len(seen), "contact_sheet": str(directory / "contact_sheet.jpg")}))


if __name__ == "__main__":
    main()
