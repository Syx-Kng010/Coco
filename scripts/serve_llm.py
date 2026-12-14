#!/usr/bin/env python3
import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--alias", default="local-model")
    parser.add_argument("--binary", type=Path,
                        default=Path(os.environ.get("LLAMA_SERVER_BIN",
                            str(ROOT / ".runtime/llama.cpp/build/bin/llama-server"))))
    args = parser.parse_args()
    if args.threads < 1 or args.context < 1 or not args.model.is_file():
        parser.error("Need a model file and positive resource settings")
    command = [str(args.binary), "-m", str(args.model.resolve()), "--alias", args.alias,
               "-c", str(args.context), "-t", str(args.threads), "-tb", str(args.threads),
               "-b", "256", "-ub", "128", "-ngl", "0", "--parallel", "1",
               "--host", "127.0.0.1", "--port", str(args.port), "--jinja", "--reasoning-budget", "0"]
    os.execv(str(args.binary), command)


if __name__ == "__main__":
    main()
