import hashlib
import io
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

URL = "https://archive.ics.uci.edu/static/public/350/default%2Bof%2Bcredit%2Bcard%2Bclients.zip"
RAW_SHA = "30c6be3abd8dcfd3e6096c828bad8c2f011238620f5369220bd60cfc82700933"
TARGET = "default.payment.next.month"
FEATURES = (
    "LIMIT_BAL", "PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6",
    *(f"BILL_AMT{i}" for i in range(1, 7)),
    *(f"PAY_AMT{i}" for i in range(1, 7)),
)


def prepare(folder=Path("data")):
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder / "credit.xls"
    if not raw.exists():
        with urlopen(URL, timeout=90) as response:
            archive = ZipFile(io.BytesIO(response.read()))
        workbook = next(name for name in archive.namelist() if name.endswith(".xls"))
        content = archive.read(workbook)
        if hashlib.sha256(content).hexdigest() != RAW_SHA:
            raise ValueError("Unexpected UCI workbook digest")
        raw.write_bytes(content)
    if hashlib.sha256(raw.read_bytes()).hexdigest() != RAW_SHA:
        raise ValueError("Unexpected UCI workbook digest")
    frame = pd.read_excel(raw, header=1).rename(columns={"default payment next month": TARGET})
    if frame.ID.duplicated().any() or not frame[TARGET].isin([0, 1]).all():
        raise ValueError("Invalid source IDs or target")
    dev, test = train_test_split(frame, test_size=.2, stratify=frame[TARGET], random_state=42)
    train, valid = train_test_split(dev, test_size=.2, stratify=dev[TARGET], random_state=42)
    for name, data in (("train", train), ("valid", valid), ("test", test)):
        data[["ID", *FEATURES, TARGET]].to_csv(folder / f"{name}.csv", index=False)


def arrays(frame):
    values = frame.loc[:, FEATURES].to_numpy(dtype=np.float32)
    labels = frame[TARGET].to_numpy()
    if not len(values) or not np.isfinite(values).all() or not np.isin(labels, [0, 1]).all():
        raise ValueError("Invalid scoring data")
    return values, labels.astype(np.float32)


if __name__ == "__main__":
    prepare()
