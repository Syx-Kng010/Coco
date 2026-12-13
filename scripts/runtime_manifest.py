#!/usr/bin/env python3
"""Record the actual WSL environment without replacing the original lockfile."""
import json
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    data = {"architecture": platform.machine(), "backend": "cpu",
            "revisions": {repo: subprocess.check_output(["git", "-C", str(ROOT / ".runtime" / repo),
                                                         "rev-parse", "HEAD"], text=True).strip()
                          for repo in ("llama.cpp", "whisper.cpp")},
            "versions": {"python": platform.python_version(),
                         "llama_server": subprocess.check_output([str(ROOT / ".runtime/llama.cpp/build/bin/llama-server"),
                                                                  "--version"], stderr=subprocess.STDOUT, text=True).strip()},
            "python_dependencies": subprocess.check_output([str(ROOT / ".venv/bin/python"), "-m", "pip", "freeze"], text=True).splitlines(),
            "dependency_note": "Original requirements-lock.txt retained; WSL Python 3.14 environment resolved from requirements-simulation.txt."}
    (ROOT / "deploy/runtime-manifest.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
