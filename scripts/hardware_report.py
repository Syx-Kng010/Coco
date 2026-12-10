#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import platform
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"platform": platform.platform(), "architecture": platform.machine()}
    for name, command in {"cpu": ["lscpu"], "memory": ["free", "-h"], "block_devices": ["lsblk"],
                          "disk": ["df", "-h", "."], "pci": ["lspci"]}.items():
        if shutil.which(command[0]):
            report[name] = subprocess.run(command, capture_output=True, text=True, check=False).stdout
        else:
            report[name] = "command unavailable"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
