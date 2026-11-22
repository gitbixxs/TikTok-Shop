import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/gallery_release_20261122"
CHOICES = {
    "1729542733703322446": {"title": "REDHUT tragbarer Dampfreiniger", "term": "einen tragbaren Dampfreiniger", "images": [(1, (.25, .16, 1, .99)), (2, (.40, .35, 1, .65)), (7, (.10, .15, .51, .43)), (7, (.53, .58, .94, .84))]},
    "1729503772398951157": {"title": "USB-Neon-Lichtstreifen", "term": "einen USB-Lichtstreifen", "images": [(5, (.18, .03, .97, .56)), (1, (0, .18, 1, .56)), (9, (.02, .19, .98, .53))]},
    "1729880512528423341": {"title": "RGB-LED-Lichtstreifen", "term": "einen LED-Lichtstreifen", "images": [(5, (.02, .20, .98, .99)), (3, (0, .50, 1, .99)), (6, (.02, .28, .62, .74))]},
    "1729478265752820084": {"title": "Geedel Rotationsreibe", "term": "eine Rotationsreibe", "images": [(1, (0, 0, 1, 1)), (2, (.02, .18, .50, .66)), (3, (.05, .20, .95, .90)), (6, (0, .30, 1, 1)), (8, (.15, .25, .80, .88))]},
    "1729593988561213958": {"title": "Anker magnetische Powerbank", "term": "eine magnetische Powerbank", "images": [(2, (.02, .25, .68, .72)), (3, (.15, .38, .98, .88)), (5, (0, .20, 1, .70))]},
}


def main(refresh=False):
    text_mode = 'w' if refresh else 'x'
    binary_mode = 'wb' if refresh else 'xb'
    updates = []
    lubluelu = json.loads((OUT / "lubluelu/production_gallery.json").read_text(encoding="utf-8"))
    updates.append({key: lubluelu[key] for key in ("product_key", "packshot_image_url", "product_images_json")})
    for product_id, choice in CHOICES.items():
        directory = OUT / "other_de" / product_id
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        assets, thumbs = [], []
        for index, (number, fractional) in enumerate(choice["images"], 1):
            record = next(r for r in manifest["images"] if r["index"] == number)
            data = (directory / record["file"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != record["sha256"]:
                raise ValueError("Original gallery image changed")
            with Image.open(directory / record["file"]) as original:
                picture = original.convert("RGB")
                box = tuple(round(v * (picture.width if i % 2 == 0 else picture.height)) for i, v in enumerate(fractional))
                cropped = picture.crop(box)
            if min(cropped.size) < 128 or max(cropped.size) > 8192:
                raise ValueError("Unsuitable preview dimensions")
            path = directory / f"motif_{index}.png"
            with path.open(binary_mode) as output:
                cropped.save(output, format="PNG")
            crop = [box[0], box[1], box[2] - box[0], box[3] - box[1]]
            url = record["url"] + "#tts_crop=" + ",".join(map(str, crop))
            assets.append({"url": url, "source_url": record["url"], "source_sha256": record["sha256"], "pixel_sha256": hashlib.sha256(cropped.tobytes()).hexdigest(), "crop": crop, "size": cropped.size, "motif": "Motiv " + str(index), "source_file": record["file"]})
            thumbs.append(ImageOps.contain(cropped, (290, 340)))
        if len({a["pixel_sha256"] for a in assets}) != len(assets):
            raise ValueError("Duplicate motif pixels")
        review = {"status": "pending", "product_id": manifest["product_key"], "de_product_id": product_id, "source_url": manifest["source_url"], "scope": "production_exact_de_listing", "revision": hashlib.sha256(json.dumps(assets, sort_keys=True).encode()).hexdigest()[:12], "urls": [a["url"] for a in assets], "assets": assets, "caption_title": choice["title"], "spoken_term_acc": choice["term"], "reviewed_by": "", "reviewed_at": "", "prepared_at": "2026-11-22", "review_note": "Exact DE listing; curated deterministic crops exclude model faces, before/after panels and major advertising claims. Human identity, variant and quality approval still required."}
        sheet = Image.new("RGB", (len(thumbs) * 300, 390), "white")
        for index, thumb in enumerate(thumbs):
            x = index * 300
            sheet.paste(thumb, (x + (300 - thumb.width) // 2, 35 + (340 - thumb.height) // 2))
            ImageDraw.Draw(sheet).text((x + 10, 10), "Motiv " + str(index + 1), fill="black")
        sheet.save(directory / "selected_contact_sheet.jpg", quality=94)
        with (directory / "selected_pending_review.json").open(text_mode, encoding="utf-8") as output:
            json.dump(review, output, ensure_ascii=False, indent=2)
        updates.append({"product_key": manifest["product_key"], "packshot_image_url": review["urls"][0], "product_images_json": json.dumps(review["urls"] + [review], ensure_ascii=False)})
    with (OUT / "table_updates.json").open(text_mode, encoding="utf-8") as output:
        json.dump(updates, output, ensure_ascii=False, indent=2)
    print(json.dumps({"updates": len(updates), "approved_galleries": 1, "pending_human_galleries": 5, "file": str(OUT / 'table_updates.json')}))


if __name__ == "__main__":
    import sys
    main('--refresh' in sys.argv)
