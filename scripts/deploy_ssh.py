#!/usr/bin/env python3
"""Copy source and bootstrap an existing VM. Does not create/bill a cloud account."""
import argparse
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", help="ubuntu@VM_IP or an SSH alias")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--fetch-models", action="store_true")
    args = parser.parse_args()
    if args.target.startswith("-") or any(c.isspace() for c in args.target):
        parser.error("Invalid SSH target")
    options = ["-p", str(args.port)]
    if args.identity:
        options += ["-i", str(args.identity.expanduser())]
    ssh = ["ssh", *options, args.target]
    subprocess.run([*ssh, "mkdir -p Projects/Coco"], check=True)
    subprocess.run(["rsync", "-az", "-e", shlex.join(["ssh", *options]),
                    "--exclude=.git/", "--exclude=.venv/", "--exclude=.runtime/",
                    "--exclude=.env", "--exclude=models/", "--exclude=__pycache__/",
                    "--exclude=.pytest_cache/", "--exclude=output/", "--exclude=logs/",
                    "--exclude=evaluation/results/", "--exclude=*.tfstate*", "--exclude=.terraform/",
                    str(ROOT) + "/", f"{args.target}:Projects/Coco/"], check=True)
    subprocess.run([*ssh, "cd Projects/Coco && bash scripts/bootstrap_ubuntu.sh"], check=True)
    if args.fetch_models:
        subprocess.run([*ssh, "cd Projects/Coco && .venv/bin/python scripts/fetch_models.py --all"], check=True)


if __name__ == "__main__":
    main()
