import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from scoring.data import arrays
from scoring.train import ScoreNet, make_session, predict, validate_export


def measure(run, sync, batch, repeats=200):
    for _ in range(30):
        run()
    sync()
    times = []
    for _ in range(repeats):
        start = perf_counter()
        run()
        sync()
        times.append(perf_counter() - start)
    return {"batch": batch, "p50_ms": 1000 * float(np.median(times)),
            "p95_ms": 1000 * float(np.percentile(times, 95)),
            "rows_per_second": batch * repeats / sum(times)}


def benchmark(data=Path("data"), artifacts=Path("artifacts")):
    torch.set_num_threads(1)
    x, y = arrays(pd.read_csv(data / "test.csv"))
    weights = torch.load(artifacts / "pytorch.pt", weights_only=True, map_location="cpu")
    model = ScoreNet(weights["center"], weights["scale"])
    model.load_state_dict(weights)
    model.eval()
    validate_export(model, artifacts, x, y)
    sessions = {variant: make_session(artifacts / f"{variant}.onnx") for variant in ("v1", "v2")}
    output = {"cpu": platform.processor() or platform.machine(), "torch": torch.__version__,
              "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None, "results": []}
    for count in (1, 32, 128, 1024):
        sample = np.ascontiguousarray(x[:count])
        tensor = torch.from_numpy(sample)
        model.to("cpu")
        with torch.inference_mode():
            output["results"].append(dict(runtime="torch_cpu", **measure(lambda: model(tensor), lambda: None, count)))
            for variant, session in sessions.items():
                output["results"].append(dict(runtime=f"onnx_cpu_{variant}",
                                              **measure(lambda: predict(session, sample), lambda: None, count)))
            if output["gpu"]:
                model.to("cuda")
                output["results"].append(dict(runtime="torch_cuda_host_to_host",
                                              **measure(lambda: model(tensor.to("cuda")).cpu(),
                                                        torch.cuda.synchronize, count)))
    return output


if __name__ == "__main__":
    result = benchmark()
    Path("artifacts/benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))
