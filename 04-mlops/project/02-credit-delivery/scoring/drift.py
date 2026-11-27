import argparse
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset
from sklearn.metrics import roc_auc_score

from scoring.data import FEATURES, TARGET


def monitor(reference, current, model):
    snapshot = Report([DataDriftPreset(drift_share=.3)]).run(
        current_data=current[list(FEATURES)], reference_data=reference[list(FEATURES)]
    )
    drift = snapshot.dict()
    checks = drift["metrics"]
    summary = next(row for row in checks if isinstance(row.get("value"), dict)
                   and "share" in row["value"])
    share = float(summary["value"]["share"])
    session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])

    def scored(frame):
        features = frame[list(FEATURES)].to_numpy(dtype=np.float32)
        return session.run(["probability"], {"features": features})[0]

    outcome = {"data_drift_share": share, "data_drift": share >= .3,
               "labels_available": TARGET in current and current[TARGET].nunique() == 2,
               "performance_decay": None, "conditional_drift": None}
    if outcome["labels_available"]:
        baseline, observed = scored(reference), scored(current)
        base_auc = float(roc_auc_score(reference[TARGET], baseline))
        current_auc = float(roc_auc_score(current[TARGET], observed))
        groups = []
        for low, high in zip((0, .2, .4, .6, .8), (.2, .4, .6, .8, 1.01)):
            a = reference.loc[(baseline >= low) & (baseline < high), TARGET]
            b = current.loc[(observed >= low) & (observed < high), TARGET]
            if min(len(a), len(b)) >= 50:
                groups.append(float(abs(a.mean() - b.mean())))
        outcome.update(reference_auc=base_auc, current_auc=current_auc,
                       performance_decay=base_auc - current_auc > .05,
                       conditional_drift=max(groups) > .12 if groups else None,
                       comparable_score_bands=len(groups))
    outcome["retrain_needed"] = any(outcome[k] is True for k in
                                     ("data_drift", "performance_decay", "conditional_drift"))
    return outcome, snapshot


def write_reports(reference, current, model, destination):
    result, report = monitor(pd.read_csv(reference), pd.read_csv(current), model)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "drift.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    report.save_html(str(destination / "drift.html"))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, default=Path("data/test.csv"))
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=Path("artifacts/v1.onnx"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    args = parser.parse_args()
    print(json.dumps(write_reports(args.reference, args.current, args.model, args.reports), indent=2))
