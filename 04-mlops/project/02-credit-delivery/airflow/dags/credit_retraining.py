import os
import subprocess
from pathlib import Path

from airflow.sdk import dag, task
from pendulum import datetime

@dag(schedule="0 2 * * *", start_date=datetime(2026, 11, 1, tz="UTC"),
     catchup=False, max_active_runs=1, is_paused_upon_creation=False, tags=["credit-scoring"])
def credit_retraining():
    @task
    def check_and_train():
        root = Path(os.environ.get("CREDIT_WORKSPACE", "/app"))
        batches = root / "incoming"
        for path in sorted(batches.glob("*.csv")):
            subprocess.run(
                [os.environ.get("SCORING_PYTHON", "/opt/airflow/scoring/bin/python"), "-m", "scoring.retrain",
                 "--incoming", str(path), "--workspace", str(root / "retraining")],
                cwd=root, check=True,
            )

    check_and_train()


credit_retraining()
