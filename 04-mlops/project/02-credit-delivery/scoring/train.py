import argparse
import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import pandas as pd
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from sklearn.metrics import average_precision_score, roc_auc_score
from torch import nn

from scoring.data import FEATURES, arrays


class ScoreNet(nn.Module):
    def __init__(self, center, scale):
        super().__init__()
        self.register_buffer("center", torch.as_tensor(center))
        self.register_buffer("scale", torch.as_tensor(scale))
        self.layers = nn.Sequential(nn.Linear(len(FEATURES), 64), nn.ReLU(),
                                    nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))

    def logits(self, features):
        return self.layers((features - self.center) / self.scale).squeeze(-1)

    def forward(self, features):
        return torch.sigmoid(self.logits(features))


def make_session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def predict(session, features):
    return session.run(["probability"], {"features": features})[0]


def quality(labels, probabilities):
    return {"roc_auc": float(roc_auc_score(labels, probabilities)),
            "average_precision": float(average_precision_score(labels, probabilities))}


def validate_export(model, output, x, y):
    onnx.checker.check_model(str(output / "v1.onnx"))
    onnx.checker.check_model(str(output / "v2.onnx"))
    with torch.inference_mode():
        expected = model(torch.from_numpy(x)).numpy()
    full = predict(make_session(output / "v1.onnx"), x)
    compact = predict(make_session(output / "v2.onnx"), x)
    np.testing.assert_allclose(expected, full, atol=2e-6, rtol=1e-5)
    report = {"pytorch": quality(y, expected), "onnx": quality(y, full),
              "quantized": quality(y, compact),
              "onnx_max_abs_error": float(np.max(np.abs(full - expected))),
              "int8_max_abs_error": float(np.max(np.abs(compact - full))),
              "sizes_bytes": {name: (output / name).stat().st_size for name in ("v1.onnx", "v2.onnx")}}
    if report["onnx"]["roc_auc"] - report["quantized"]["roc_auc"] > .01:
        raise ValueError("Quantization ROC-AUC drop exceeds 0.01")
    return report


def train(data, output, seed=42):
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    paths = {name: pd.read_csv(data / f"{name}.csv") for name in ("train", "valid", "test")}
    identities = [set(f.ID) for f in paths.values()]
    if any(len(ids) != len(frame) for ids, frame in zip(identities, paths.values())) or any(
            a & b for i, a in enumerate(identities) for b in identities[i + 1:]):
        raise ValueError("Splits contain duplicate or shared identities")
    x, y = arrays(paths["train"])
    xv, yv = arrays(paths["valid"])
    xt, yt = arrays(paths["test"])
    model = ScoreNet(x.mean(axis=0), np.maximum(x.std(axis=0), 1e-6))
    optimizer = torch.optim.AdamW(model.parameters(), lr=.001)
    loss_fn = nn.BCEWithLogitsLoss()
    features, labels = torch.from_numpy(x), torch.from_numpy(y)
    best_auc, best_weights = -1., None
    for _ in range(16):
        model.train()
        for indexes in torch.randperm(len(x)).split(256):
            optimizer.zero_grad()
            loss_fn(model.logits(features[indexes]), labels[indexes]).backward()
            optimizer.step()
        model.eval()
        with torch.inference_mode():
            auc = roc_auc_score(yv, model(torch.from_numpy(xv)).numpy())
        if auc > best_auc:
            best_auc = auc
            best_weights = {key: value.detach().clone() for key, value in model.state_dict().items()}
    model.load_state_dict(best_weights)
    output.mkdir(parents=True, exist_ok=True)
    torch.save(best_weights, output / "pytorch.pt")
    torch.onnx.export(model, torch.from_numpy(xt[:4]), output / "v1.onnx",
                      dynamo=False, input_names=["features"], output_names=["probability"],
                      dynamic_axes={"features": {0: "batch"}, "probability": {0: "batch"}},
                      opset_version=17)
    quantize_dynamic(output / "v1.onnx", output / "v2.onnx", weight_type=QuantType.QInt8)
    report = validate_export(model, output, xt, yt)
    report["split_sizes"] = {name: len(f) for name, f in paths.items()}
    report["validation_roc_auc"] = float(best_auc)
    report["feature_order"] = list(FEATURES)
    (output / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.output, args.seed), indent=2))
