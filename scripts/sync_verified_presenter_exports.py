import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "U4KJpBjh3UUKyRHc": "TTS_05_Presenter_Reel_Factory.json",
    "FqFKRu8U0oTPzuF4": "TTS_06_Presenter_Spec_Builder.json",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshots", nargs=2, type=Path)
    args = parser.parse_args()
    exports = {}
    for path in args.snapshots:
        snapshot = json.loads(path.read_text(encoding="utf-8-sig"))["workflow"]
        workflow_id = snapshot["id"]
        if workflow_id not in EXPECTED or workflow_id in exports:
            raise ValueError("Unexpected or duplicate workflow identity")
        if snapshot["versionId"] != snapshot["activeVersionId"]:
            raise ValueError("Saved and published versions differ")
        schedules = [n for n in snapshot["nodes"] if n["type"] == "n8n-nodes-base.scheduleTrigger"]
        if not schedules or any(not n.get("disabled") for n in schedules) or snapshot["triggerCount"] != 0:
            raise ValueError("Schedules must remain disabled until human video approval")
        export = {key: snapshot[key] for key in ("id", "name", "nodes", "connections", "settings", "active", "versionId", "activeVersionId", "triggerCount", "description")}
        if "nodeGroups" in snapshot:
            export["nodeGroups"] = snapshot["nodeGroups"]
        target = ROOT / "n8n_workflows" / EXPECTED[workflow_id]
        if not target.is_file():
            raise ValueError("Expected existing workflow export")
        exports[workflow_id] = (target, export)
    for target, export in exports.values():
        target.write_text(json.dumps(export, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"file": target.name, "version": export["activeVersionId"], "triggerCount": export["triggerCount"]}))


if __name__ == "__main__":
    main()
