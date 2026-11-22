import argparse
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import imageio_ffmpeg
import requests
from PIL import Image, ImageDraw


def verify_evidence(directory):
    review = json.loads((directory / "review.json").read_text(encoding="utf-8"))
    spec = review["build_spec"][0]
    if spec.get("voice_engine") != "edge" or spec.get("edge_voice") != "de-DE-FlorianMultilingualNeural":
        raise ValueError("Wrong actual execution voice configuration")
    if len(review["tts_segments"]) != 5:
        raise ValueError("Expected five actual narration segments")
    gallery = spec["product_images_review"]
    compare_pixels = "sha256" not in gallery
    expected = {a["url"]: a["pixel_sha256"] for a in gallery.get("assets", [])} if compare_pixels else dict(zip(gallery["urls"], gallery["sha256"]))
    if set(expected) != set(gallery["urls"]):
        raise ValueError("Missing approved-image hashes")
    session = requests.Session()
    session.trust_env = False
    checks = []
    for asset in review["staged_assets"]:
        if asset["key"] not in expected:
            continue
        parts = urlsplit(asset["file_url"])
        if parts.scheme != "https" or parts.netloc != "ffmpeg.mafrapi.eu" or not parts.path.startswith("/temp/"):
            raise ValueError("Unexpected staged image origin")
        response = session.get(asset["file_url"], timeout=(10, 30), allow_redirects=False)
        response.raise_for_status()
        if compare_pixels:
            with Image.open(io.BytesIO(response.content)) as image:
                content = image.convert('RGB').tobytes()
        else:
            content = response.content
        digest = hashlib.sha256(content).hexdigest()
        if digest != expected[asset["key"]]:
            raise ValueError("Renderer image differs from human-approved source pixels")
        checks.append({"original": asset["key"], "staged": asset["file_url"], "sha256": digest, "hash_basis": "RGB_pixels" if compare_pixels else "file_bytes"})
    if len(checks) != len(expected):
        raise ValueError("Not all approved images were verified at renderer")
    receipt = review["draft_receipt"][0]
    body = json.loads(receipt["zernio_body"])
    if receipt.get("publish_status") != "draft_in_inbox" or body["tiktokSettings"].get("draft") is not True or body["tiktokSettings"].get("is_ai_generated") is not True:
        raise ValueError("Missing AI-disclosed draft confirmation")
    video_url = receipt["final_video_url"].replace("https://media.zernio.com/temp/", "https://media.zernio.com/media/", 1)
    parts = urlsplit(video_url)
    if parts.scheme != "https" or parts.netloc != "media.zernio.com" or not parts.path.startswith("/media/"):
        raise ValueError("Unexpected Zernio media origin")
    response = session.get(video_url, timeout=(10, 60), allow_redirects=False)
    response.raise_for_status()
    digest = hashlib.sha256(response.content).hexdigest()
    if digest != review["video_sha256"]:
        raise ValueError("Zernio video differs from locally reviewed render")
    result = {"execution_id": review["execution"]["id"], "staged_image_checks": checks,
              "zernio_video_sha256": digest, "zernio_post_id": receipt["zernio_post_id"],
              "voice_engine": spec["voice_engine"], "edge_voice": spec["edge_voice"], "tts_segments": 5,
              "draft": True, "is_ai_generated": True, "human_video_review": "pending"}
    with (directory / "evidence_checks.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-json", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--verify-evidence", type=Path)
    args = parser.parse_args()
    if args.verify_evidence:
        verify_evidence(args.verify_evidence)
        return
    if not args.execution_json or not args.output_dir:
        parser.error("--execution-json and --output-dir required for render download")
    payload = json.loads(args.execution_json.read_text(encoding="utf-8-sig"))
    runs = payload["data"]["resultData"]["runData"]
    def outputs(name):
        return [item["json"] for run in runs.get(name, []) for branch in run.get("data", {}).get("main", []) for item in branch]
    tts_files = [{key: item.get('binary', {}).get('voice', {}).get(key) for key in ('mimeType', 'fileName', 'fileSize')} for run in runs.get('Generate TTS Segments', []) for branch in run.get('data', {}).get('main', []) for item in branch]
    rendered = outputs("Render Presenter Reel")
    if len(rendered) != 1:
        raise ValueError("Expected one completed render")
    record = rendered[0]
    url = record.get("reel_url") or record.get("video_url") or record.get("url") or record.get("output_url")
    parts = urlsplit(url or "")
    if parts.scheme != "https" or parts.netloc != "ffmpeg.mafrapi.eu" or not parts.path.startswith("/temp/"):
        raise ValueError("Unexpected rendered video origin: " + str(record.keys()))
    args.output_dir.mkdir(exist_ok=False)
    session = requests.Session()
    session.trust_env = False
    with session.get(url, stream=True, timeout=(10, 90), allow_redirects=False) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Video redirect is not accepted")
        size = 0
        video = args.output_dir / "reel.mp4"
        with video.open("xb") as output:
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > 80 * 1024 * 1024:
                    raise ValueError("Video exceeds review download limit")
                output.write(chunk)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    probe = subprocess.run([ffmpeg, "-i", str(video), "-f", "null", "-"], capture_output=True, text=True)
    if probe.returncode:
        raise ValueError("Final video does not decode: " + probe.stderr[-1000:])
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe.stderr)
    seconds = sum(float(value) * scale for value, scale in zip(duration.groups(), [3600, 60, 1])) if duration else None
    subprocess.run([ffmpeg, "-i", str(video), "-vf", "fps=1/2,scale=180:320", "-frames:v", "30", str(args.output_dir / "frame_%02d.png")], capture_output=True, check=True)
    files = sorted(args.output_dir.glob("frame_*.png"))
    sheet = Image.new("RGB", (1080, 345 * ((len(files) + 5) // 6)), "white")
    for index, path in enumerate(files):
        with Image.open(path) as frame:
            x, y = index % 6 * 180, index // 6 * 345
            sheet.paste(frame, (x, y + 25))
            ImageDraw.Draw(sheet).text((x + 5, y + 5), f"~{index * 2 + 1}s", fill="black")
    sheet.save(args.output_dir / "contact_sheet.jpg", quality=94)
    summary = {"execution": payload["execution"], "video_url": url, "duration_seconds": seconds,
               "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(), "bytes": size,
               "build_spec": outputs("Build Reel Spec"), "tts_segments": outputs("Generate TTS Segments"), "tts_files": tts_files,
               "staged_assets": outputs("Attach Asset Key"), "render_spec": outputs("Assemble Render Spec"),
               "render_response": rendered, "draft_payload": outputs("Prepare Zernio Draft Payload"),
               "draft_receipt": outputs("Validate Draft Receipt"), "human_video_review": "pending"}
    with (args.output_dir / "review.json").open("x", encoding="utf-8") as output:
        json.dump(summary, output, ensure_ascii=False, indent=2)
    print(json.dumps({"execution_id": payload["execution"]["id"], "duration_seconds": seconds,
                      "frame_count": len(files), "bytes": size, "review_dir": str(args.output_dir)}))


if __name__ == "__main__":
    main()
