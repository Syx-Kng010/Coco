#!/usr/bin/env python3
"""Limit the workflow to four physical CPU cores; inherit limits in children.

Memory is enforced by systemd-run --user --scope when available (see README).
Without a cgroup this script reports the missing limit instead of claiming one.
"""
import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error("Provide the command to run")
    allowed = os.sched_getaffinity(0)
    cores = {}
    for cpu in sorted(allowed):
        topology = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        key = ((topology / "physical_package_id").read_text().strip(),
               (topology / "core_id").read_text().strip())
        cores.setdefault(key, cpu)
    cpus = list(cores.values())[:4]
    os.sched_setaffinity(0, cpus)
    os.environ.update(OMP_NUM_THREADS="4", OPENBLAS_NUM_THREADS="4")
    manifest = {"affinity": cpus, "llm_threads": 4, "backend": "cpu", "gpu_layers": 0,
                "target_device": "Samsung Galaxy Z Flip5", "context": 2048,
                "note": "x86-64 WSL resource profile, not Snapdragon emulation"}
    try:
        cgroup = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1].lstrip("/")
        manifest["cgroup_memory_max"] = (cgroup / "memory.max").read_text().strip()
        manifest["cgroup_cpu_max"] = (cgroup / "cpu.max").read_text().strip()
    except (OSError, IndexError):
        manifest["cgroup_memory_max"] = "unavailable"
    Path("logs").mkdir(exist_ok=True)
    Path("logs/phone-profile.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest), flush=True)
    os.execvp(args.command[0], args.command)


if __name__ == "__main__":
    main()
