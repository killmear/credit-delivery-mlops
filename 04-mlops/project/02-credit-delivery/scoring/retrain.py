import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import pandas as pd

from scoring.data import FEATURES, TARGET
from scoring.drift import write_reports
from scoring.train import train


def refresh(incoming, workspace, data=Path("data"), artifacts=Path("artifacts"), force=False):
    raw = incoming.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()[:16]
    candidate = workspace / "candidates" / digest
    if (candidate / "validation.json").is_file():
        return str(candidate)
    current = pd.read_csv(incoming)
    if not current.ID.is_unique or set(current.ID) & set(
        pd.concat([pd.read_csv(data / f"{split}.csv", usecols=["ID"])
                   for split in ("train", "valid", "test")]).ID
    ):
        raise ValueError("Incoming IDs overlap the original dataset or contain duplicates")
    decision = write_reports(data / "test.csv", incoming, artifacts / "v1.onnx",
                             workspace / "monitoring" / digest)
    if not decision["labels_available"] or not (force or decision["retrain_needed"]):
        return None
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        source = pd.read_csv(data / "train.csv")
        pd.concat([source, current[["ID", *FEATURES, TARGET]]]).to_csv(folder / "train.csv", index=False)
        for split in ("valid", "test"):
            (folder / f"{split}.csv").write_bytes((data / f"{split}.csv").read_bytes())
        candidate.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=candidate.parent) as staging:
            output = Path(staging) / "model"
            metrics = train(folder, output)
            before = json.loads((artifacts / "validation.json").read_text(encoding="utf8"))
            if metrics["quantized"]["roc_auc"] < before["quantized"]["roc_auc"] - .02:
                raise ValueError("Candidate exceeds the allowed ROC-AUC loss on the holdout")
            output.replace(candidate)
    return str(candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--incoming", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path("artifacts/incoming"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    print(refresh(args.incoming, args.workspace, force=args.force))
