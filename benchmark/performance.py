import os
import platform
from threading import Event, Thread
from time import perf_counter

import psutil


def hardware_info():
    from pathlib import Path
    data = {"platform": platform.platform(), "architecture": platform.machine(),
            "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False),
            "ram_bytes": psutil.virtual_memory().total,
            "cpu_affinity": psutil.Process().cpu_affinity() if hasattr(psutil.Process(), "cpu_affinity") else None}
    try:
        relative = Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1].lstrip("/")
        cgroup = Path("/sys/fs/cgroup") / relative
        data["cgroup_limits"] = {name: (cgroup / name).read_text().strip()
                                 for name in ("memory.max", "memory.swap.max", "cpu.max")}
    except (OSError, IndexError):
        pass
    return data


class ResourceSampler:
    """Sample Python + descendants + explicit resident server PID trees.

    RSS is the sum of process RSS (shared pages can be counted twice).
    cpu_percent uses 100% per fully occupied logical CPU, not whole-machine CPU.
    """
    def __init__(self, server_pids=(), interval=0.05):
        self.roots = {os.getpid(), *server_pids}
        self.interval = interval
        self.stop = Event()
        self.peak_rss = 0
        self.cpu_seconds = 0.0
        self.previous_cpu = {}
        self.seen = set()

    def sample(self):
        processes = {}
        for pid in self.roots:
            try:
                process = psutil.Process(pid)
                for item in [process, *process.children(recursive=True)]:
                    processes[item.pid] = item
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        rss = 0
        for pid, process in processes.items():
            try:
                with process.oneshot():
                    key = (pid, process.create_time())
                    rss += process.memory_info().rss
                    times = process.cpu_times()
                    cpu = times.user + times.system
                # New child processes start after sampling begins; include their CPU.
                baseline = self.previous_cpu.get(key, 0 if key[1] >= self.wall_start else cpu)
                self.cpu_seconds += max(0, cpu - baseline)
                self.previous_cpu[key] = cpu
                self.seen.add(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        self.peak_rss = max(self.peak_rss, rss)

    def _run(self):
        while not self.stop.wait(self.interval):
            self.sample()

    def __enter__(self):
        import time
        self.wall_start = time.time()
        self.start = perf_counter()
        self.sample()
        self.thread = Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.sample()

    def report(self):
        elapsed = perf_counter() - self.start
        return {"sampled_peak_rss_mib": self.peak_rss / 1024**2,
                "process_cpu_percent": self.cpu_seconds / elapsed * 100 if elapsed else 0,
                "sample_interval_ms": self.interval * 1000, "observed_pids": sorted(self.seen),
                "server_roots": sorted(self.roots - {os.getpid()})}
