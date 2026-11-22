import hashlib
import json
import random
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "output" / "lubluelu_de_gallery_14374"
PRODUCT_KEY = "prod_lubluelu_waschsauger_600w_tragbarer_te"
POOL = ["selpz4.png", "u15h88.png", "sklwct.png", "fc5919.png"]
PROMPT = "The same man from the reference image speaks naturally to the camera in the same bright room. Preserve his identity, hairstyle, clothing and facial features. Restrained, realistic articulation with modest jaw openings and relaxed lips. Subtle head movements and natural blinking. After the spoken sentence ends, he rests with his mouth gently closed. Static camera, no cuts, no new objects."


def main():
    target = DIRECTORY / "approved_test_spec.json"
    if target.exists():
        raise ValueError("Test spec already exists; inspect it instead of generating another attempt")
    approved = json.loads((DIRECTORY / "candidates.json").read_text(encoding="utf-8"))
    if approved["product_id"] != "1729519377955920876":
        raise ValueError("Wrong product")
    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": "Mozilla/5.0"})
    images = []
    for candidate in approved["candidates"]:
        if candidate["human_review"] != "accepted" or candidate.get("approval_scope") != "controlled_test_draft":
            raise ValueError("Explicit test approval missing")
        filename = candidate["file"]
        if filename not in {"image_09_candidate.png", "image_08_candidate.png"}:
            raise ValueError("Unexpected approved asset")
        data = (DIRECTORY / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != candidate["sha256"]:
            raise ValueError("Approved asset changed")
        receipt = DIRECTORY / (filename + ".upload.json")
        if receipt.exists():
            url = json.loads(receipt.read_text(encoding="utf-8"))["url"]
        else:
            response = session.post("https://catbox.moe/user/api.php", data={"reqtype": "fileupload"},
                                    files={"fileToUpload": (filename, data, "image/png")}, timeout=(10, 90), allow_redirects=False)
            response.raise_for_status()
            url = response.text.strip()
            if not url.startswith("https://files.catbox.moe/") or not url.endswith(".png"):
                raise ValueError("Unexpected asset upload receipt")
            with receipt.open("x", encoding="utf-8") as output:
                json.dump({"url": url, "sha256": candidate["sha256"]}, output)
        fetched = session.get(url, timeout=(10, 30), allow_redirects=False)
        fetched.raise_for_status()
        if hashlib.sha256(fetched.content).hexdigest() != candidate["sha256"]:
            raise ValueError("Staged asset hash mismatch")
        images.append(url)
    product_first = random.random() < 0.5
    hook_pose = random.randrange(len(POOL))
    cta_pose = random.choice([i for i in range(len(POOL)) if product_first or i != hook_pose])
    hook = {"id": "hook", "kind": "images" if product_first else "presenter", "text": "Du suchst einen tragbaren Polsterreiniger?"}
    if product_first:
        hook["images"] = images
    else:
        hook.update(prompt=PROMPT, presenter_image_url="https://files.catbox.moe/" + POOL[hook_pose])
    spec = {
        "product_id": PRODUCT_KEY, "de_product_id": approved["product_id"],
        "pack_quantity": "Variante und Lieferumfang vor Kauf im Shop prüfen",
        "presenter_image_url": "https://files.catbox.moe/selpz4.png",
        "voice_engine": "edge", "edge_voice": "de-DE-FlorianMultilingualNeural", "voice_ref_url": "",
        "caption_de": "Lubluelu A6-C Teppich- und Polsterreiniger. Varianten und Lieferumfang im verlinkten TikTok Shop prüfen. #tiktokshopde #polsterreiniger #haushalt #bizpunk72",
        "product_images_review": {"status": "accepted", "product_id": PRODUCT_KEY, "reviewed_by": "user", "reviewed_at": "2026-11-22", "scope": "controlled_test_draft", "urls": images, "source_url": approved["source_url"], "sha256": [c["sha256"] for c in approved["candidates"]]},
        "scenes": [hook,
                   {"id": "product", "kind": "images", "text": "Dieses Angebot zeigt einen Teppich- und Polsterreiniger mit getrennten Wassertanks.", "images": images},
                   {"id": "usage", "kind": "images", "text": "Laut Anbieter wird Wasser aufgesprüht, die Stelle mit der Bürste bearbeitet und das Schmutzwasser abgesaugt.", "images": list(reversed(images))},
                   {"id": "selection", "kind": "images", "text": "Prüfe vor dem Kauf die passende Variante, den Lieferumfang und die Pflegehinweise im Shop.", "images": images},
                   {"id": "cta", "kind": "presenter", "text": "Alle Produktdetails findest du im verlinkten Shop.", "prompt": PROMPT, "presenter_image_url": "https://files.catbox.moe/" + POOL[cta_pose]}]
    }
    row = {"reel_key": "pre_" + PRODUCT_KEY + "_v3", "spec_json": json.dumps(spec, ensure_ascii=False), "status": "queued", "zernio_post_id": "", "error": ""}
    with target.open("x", encoding="utf-8") as output:
        json.dump(row, output, ensure_ascii=False, indent=2)
    print(json.dumps({"reel_key": row["reel_key"], "images": images, "hook_kind": hook["kind"], "presenter_jobs": 1 if product_first else 2, "spec_file": str(target)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
