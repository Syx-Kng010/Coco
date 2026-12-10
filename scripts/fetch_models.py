#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path):
    checksum = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def fetch(spec):
    destination = ROOT / spec["destination"]
    if destination.exists():
        if destination.stat().st_size == spec["size"] and sha256_file(destination) == spec["sha256"]:
            print(f"Verified: {destination}", flush=True)
            return
        raise ValueError(f"Existing file failed checksum: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{spec['file']}"
    print(f"Downloading {spec['repo']}/{spec['file']} ({spec['size'] / 1024**3:.2f} GiB)", flush=True)
    checksum = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as file:
            while block := response.read(1024 * 1024):
                file.write(block)
                checksum.update(block)
                size += len(block)
        if size != spec["size"] or checksum.hexdigest() != spec["sha256"]:
            raise ValueError(f"Size/checksum mismatch: {destination.name}")
        partial.replace(destination)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def main():
    models = json.loads((ROOT / "deploy/models.json").read_text())
    parser = argparse.ArgumentParser(description="Download pinned GGUF/Whisper files; intended for VM")
    parser.add_argument("models", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        print(json.dumps(models, indent=2))
        return
    selected = list(models) if args.all else args.models
    if not selected or set(selected) - models.keys():
        parser.error(f"Choose model IDs: {', '.join(models)}")
    for name in selected:
        fetch(models[name])


if __name__ == "__main__":
    main()
