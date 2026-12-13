#!/usr/bin/env python3
"""Reproducible synthetic Vietnamese audio smoke cases, separate from human WER."""
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    baseline = json.loads((ROOT / "evaluation/test_cases.json").read_text())
    selected = {"C02", "C07", "C09", "C13", "C23", "C25", "C35", "C40"}
    audio_dir = ROOT / "data/audio/synthetic"
    audio_dir.mkdir(parents=True, exist_ok=True)
    cases = []
    with tempfile.TemporaryDirectory(prefix="coco-audio-") as directory:
        for case in baseline:
            if case["id"] not in selected:
                continue
            source = Path(directory) / "speech.wav"
            subprocess.run(["espeak-ng", "-v", "vi", "-s", "140", "-w", str(source), "--stdin"],
                           input=case["transcript"], text=True, check=True)
            destination = audio_dir / f"{case['id']}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-ac", "1", "-ar", "16000",
                            "-c:a", "pcm_s16le", str(destination)], check=True)
            cases.append({**case, "id": "A" + case["id"][1:],
                          "audio": "../" + str(destination.relative_to(ROOT)),
                          "source": "synthetic espeak-ng vi; not a human speech accuracy benchmark"})
    (ROOT / "evaluation/audio_cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
