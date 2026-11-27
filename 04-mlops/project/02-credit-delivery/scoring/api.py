import hashlib
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field, FiniteFloat
from starlette.responses import Response

FEATURE_COUNT = 19
ARTIFACTS = Path(os.environ.get("MODEL_DIR", "artifacts"))
TRAFFIC = int(os.environ.get("CANDIDATE_PERCENT", "0"))
if not 0 <= TRAFFIC <= 100:
    raise ValueError("CANDIDATE_PERCENT must be between 0 and 100")

REQUESTS = Counter("scoring_predictions", "Prediction requests", ["variant", "status"])
LATENCY = Histogram("scoring_inference_seconds", "Inference time", ["variant"])
LOGGER = logging.getLogger("uvicorn.error")


def variant_for(key, candidate_percent):
    bucket = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") % 100
    return "v2" if bucket < candidate_percent else "v1"


@asynccontextmanager
async def lifespan(app):
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    app.state.sessions = {
        version: ort.InferenceSession(str(ARTIFACTS / f"{version}.onnx"), sess_options=options,
                                      providers=["CPUExecutionProvider"])
        for version in ("v1", "v2")
    }
    yield


class Request(BaseModel):
    assignment_id: str = Field(min_length=1, max_length=128)
    features: list[FiniteFloat] = Field(min_length=FEATURE_COUNT, max_length=FEATURE_COUNT)


app = FastAPI(title="Credit Scoring Demo", lifespan=lifespan)


@app.get("/healthz")
def ready():
    return {"status": "ok", "versions": list(app.state.sessions)}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
def score(body: Request):
    version = variant_for(body.assignment_id, TRAFFIC)
    if any(abs(value) > 1e8 for value in body.features) or body.features[0] <= 0:
        raise HTTPException(status_code=422, detail="Features outside supported numeric bounds")
    started = perf_counter()
    status = "error"
    try:
        values = np.asarray([body.features], dtype=np.float32)
        probability = float(app.state.sessions[version].run(["probability"], {"features": values})[0][0])
        if not 0 <= probability <= 1:
            raise ValueError("Model returned an invalid probability")
        status = "ok"
        return {"probability": probability, "model_version": version}
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Scoring unavailable") from exc
    finally:
        elapsed = perf_counter() - started
        REQUESTS.labels(version, status).inc()
        LATENCY.labels(version).observe(elapsed)
        LOGGER.info(json.dumps({"event": "score", "variant": version, "status": status,
                                "latency_ms": round(1000 * elapsed, 3)}))
