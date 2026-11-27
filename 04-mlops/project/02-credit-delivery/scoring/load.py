import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import httpx
import numpy as np


def load(url, concurrency, count=320):
    with httpx.Client(base_url=url, timeout=10) as client:
        sample = [50000] + [0] * 18
        for i in range(8):
            client.post("/predict", json={"assignment_id": f"warmup-{i}", "features": sample}).raise_for_status()

        def request(index):
            start = perf_counter()
            response = client.post("/predict", json={"assignment_id": f"load-{index}", "features": sample})
            return 1000 * (perf_counter() - start), response.status_code

        start = perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as workers:
            results = list(workers.map(request, range(count)))
        wall = perf_counter() - start
    durations, statuses = zip(*results)
    return {"concurrency": concurrency, "requests": count, "errors": sum(code != 200 for code in statuses),
            "p50_ms": float(np.percentile(durations, 50)), "p95_ms": float(np.percentile(durations, 95)),
            "requests_per_second": count / wall}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8019")
    args = parser.parse_args()
    results = [load(args.url, size) for size in (1, 8, 32)]
    Path("reports").mkdir(exist_ok=True)
    Path("reports/http-benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    print(json.dumps(results, indent=2))
    if any(row["errors"] for row in results):
        raise SystemExit("HTTP failures during load test")
