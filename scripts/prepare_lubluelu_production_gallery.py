import hashlib
import io
import json
import math
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output/lubluelu_de_gallery_14374"
OUT = ROOT / "output/gallery_release_20261122/lubluelu"
BOXES = [(30, 187, 387, 469), (414, 187, 770, 469), (30, 490, 387, 772), (414, 490, 770, 772)]
PROBE_URL = "https://ffmpeg.mafrapi.eu/temp/83b209d18e7ca6b7_lubluelu_storage_1.png"


def fetch(session, url):
    response = session.get(url, timeout=(10, 30), allow_redirects=False)
    response.raise_for_status()
    if not response.content or len(response.content) > 8 * 1024 * 1024:
        raise ValueError("Invalid image response size")
    return response.content


def difference(a, b):
    if a.size != b.size:
        raise ValueError("Image dimensions differ")
    return math.sqrt(sum(v * v for v in ImageStat.Stat(ImageChops.difference(a, b)).rms) / 3)


def main():
    OUT.mkdir(exist_ok=True)
    target = OUT / "production_gallery.json"
    if target.exists():
        raise ValueError("Production gallery already prepared")
    approved = json.loads((SOURCE / "candidates.json").read_text(encoding="utf-8"))
    if any(c["human_review"] != "accepted" for c in approved["candidates"]):
        raise ValueError("Reviewed source images required")
    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": "Mozilla/5.0"})
    sources = {}
    for candidate in approved["candidates"]:
        data = (SOURCE / candidate["source_file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != candidate["source_sha256"]:
            raise ValueError("Reviewed source changed")
        url = candidate["source_url"].replace(":800:800.webp", ":1600:1600.webp", 1)
        content = fetch(session, url)
        high = Image.open(io.BytesIO(content)).convert("RGB")
        low = Image.open(io.BytesIO(data)).convert("RGB")
        rms = difference(high.resize(low.size, Image.Resampling.LANCZOS), low)
        if high.size != (1600, 1600) or rms > 6:
            raise ValueError("Higher-resolution rendition does not match reviewed source")
        sources[candidate["source_file"]] = {"image": high, "url": url, "sha256": hashlib.sha256(content).hexdigest(), "comparison_rms": rms}
    hero_box = tuple(v * 2 for v in approved["candidates"][0]["crop_box"])
    selections = [("device_accessories", "image_09.webp", hero_box)] + [("storage_" + str(i), "image_08.webp", tuple(v * 2 for v in box)) for i, box in enumerate(BOXES, 1)]
    assets = []
    for motif, source_file, box in selections:
        source = sources[source_file]
        picture = source["image"].crop(box)
        path = OUT / (motif + "_native.png")
        if not path.exists():
            with path.open("xb") as output:
                picture.save(output, format="PNG")
        crop = [box[0], box[1], box[2] - box[0], box[3] - box[1]]
        url = source["url"] + "#tts_crop=" + ",".join(map(str, crop))
        assets.append({"file": path.name, "path": str(path), "url": url, "source_url": source["url"], "source_sha256": source["sha256"], "pixel_sha256": hashlib.sha256(picture.tobytes()).hexdigest(), "crop": crop, "size": picture.size, "motif": motif, "source_match_rms": source["comparison_rms"]})
    if len({a["pixel_sha256"] for a in assets}) != 5:
        raise ValueError("Five distinct approved-source motifs required")
    native = Image.open(io.BytesIO(fetch(session, PROBE_URL))).convert("RGB")
    expected = Image.open(assets[1]["path"]).convert("RGB")
    native_rms = difference(native, expected)
    if native_rms > 2:
        raise ValueError("Native n8n crop differs from reviewed source-pixel crop: " + str(native_rms))
    sheet = Image.new("RGB", (1500, 430), "white")
    for index, asset in enumerate(assets):
        with Image.open(asset["path"]) as picture:
            thumb = ImageOps.contain(picture.convert("RGB"), (290, 390))
            sheet.paste(thumb, (index * 300 + (300 - thumb.width) // 2, 35 + (390 - thumb.height) // 2))
        ImageDraw.Draw(sheet).text((index * 300 + 10, 10), asset["motif"], fill="black")
    sheet.save(OUT / "contact_sheet.jpg", quality=94)
    review = {"status": "accepted", "product_id": "prod_lubluelu_waschsauger_600w_tragbarer_te", "de_product_id": "1729519377955920876", "source_url": approved["source_url"], "reviewed_by": "user", "reviewed_at": "2026-11-22", "scope": "production_approved_source_crops", "approval_basis": "User approved both source images, then approved finished video and requested production completion; deterministic crops of those same storage photos only", "urls": [a["url"] for a in assets], "assets": assets, "spoken_term_acc": "einen tragbaren Polsterreiniger", "copy": {"product": "Dieses Angebot zeigt einen Teppich- und Polsterreiniger mit getrennten Wassertanks.", "usage": "Laut Anbieter wird Wasser aufgesprüht, die Stelle mit der Bürste bearbeitet und das Schmutzwasser abgesaugt."}}
    result = {"product_key": review["product_id"], "packshot_image_url": assets[0]["url"], "product_images_json": json.dumps(review["urls"] + [review], ensure_ascii=False), "assets": assets, "native_crop_probe": {"execution_id": "14380", "rms": native_rms}}
    with target.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
    print(json.dumps({"file": str(target), "motifs": len(assets), "native_crop_match_rms": native_rms}))


def verify_full_frame():
    session = requests.Session()
    session.trust_env = False
    prepared = json.loads((OUT / "production_gallery.json").read_text(encoding="utf-8"))
    source = Image.open(io.BytesIO(fetch(session, prepared["assets"][1]["source_url"]))).convert("RGB")
    stored = Image.open(io.BytesIO(fetch(session, "https://ffmpeg.mafrapi.eu/temp/645f918bdddf2519_lubluelu_storage_1.png"))).convert("RGB")
    rms = difference(source, stored)
    if rms != 0:
        raise ValueError("Full-frame native crop changed source pixels")
    result = {"execution_id": "14381", "size": source.size, "native_full_frame_rms": rms, "crop_box": [0, 0, 8192, 8192]}
    with (OUT / "native_full_frame_proof.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
    print(json.dumps(result))


def verify_release(snapshot):
    from concurrent.futures import ThreadPoolExecutor
    payload = json.loads(Path(snapshot).read_text(encoding='utf-8'))
    runs = payload['data']['resultData']['runData']['Stage Reviewed Crop']
    staged = [item['json'] for run in runs for branch in run['data']['main'] for item in branch]
    updates = json.loads((OUT.parent / 'table_updates.json').read_text(encoding='utf-8'))
    expected = [asset for update in updates for value in json.loads(update['product_images_json']) if isinstance(value, dict) for asset in value['assets']]
    if len(staged) != len(expected):
        raise ValueError('Staged gallery count differs from prepared assets')
    def check(pair):
        stored, asset = pair
        url = stored.get('file_url', '')
        if not url.startswith('https://ffmpeg.mafrapi.eu/temp/'):
            raise ValueError('Unexpected staged origin')
        session = requests.Session()
        session.trust_env = False
        data = fetch(session, url)
        with Image.open(io.BytesIO(data)) as image:
            picture = image.convert('RGB')
        pixels = hashlib.sha256(picture.tobytes()).hexdigest()
        if pixels != asset['pixel_sha256'] or list(picture.size) != list(asset['size']):
            raise ValueError('Native staged pixels differ from prepared crop: ' + asset['motif'])
        return {'url': url, 'crop': asset['crop'], 'pixel_sha256': pixels, 'file_sha256': hashlib.sha256(data).hexdigest(), 'size': picture.size}
    with ThreadPoolExecutor(max_workers=4) as pool:
        proof = list(pool.map(check, zip(staged, expected)))
    with (OUT.parent / 'native_release_proof_14382.json').open('x', encoding='utf-8') as output:
        json.dump({'execution_id': '14382', 'verified_motifs': len(proof), 'all_pixels_exact': True, 'assets': proof}, output, indent=2)
    print(json.dumps({'verified_motifs': len(proof), 'lubluelu_motifs': 5, 'all_pixels_exact': True}))


if __name__ == "__main__":
    import sys
    if "--verify-full-frame" in sys.argv:
        verify_full_frame()
    elif "--verify-release" in sys.argv:
        verify_release(sys.argv[sys.argv.index('--verify-release') + 1])
    else:
        main()
