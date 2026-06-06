from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .jobs import JobManager
from .models import AnalyzeAcceptedResponse, AnalyzeRequest, JobSnapshot

app = FastAPI(title="TruthCourt AI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs = JobManager()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/analyze", response_model=AnalyzeAcceptedResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeAcceptedResponse:
    job_id = jobs.create_job(request.text)
    return AnalyzeAcceptedResponse(job_id=job_id, status="queued")


@app.get("/api/analyze/{job_id}", response_model=JobSnapshot)
async def get_job(job_id: str) -> JobSnapshot:
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/api/analyze/{job_id}/stream")
async def stream_job(job_id: str) -> StreamingResponse:
    if not jobs.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return StreamingResponse(jobs.stream(job_id), media_type="text/event-stream")
