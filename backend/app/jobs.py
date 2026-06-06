from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from time import perf_counter
from uuid import uuid4

from langsmith import traceable, tracing_context

from .config import settings
from .models import AgentCard, AgentStatus, JobSnapshot, SseEnvelope
from .workflow import build_agent_cards, build_workflow


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, JobSnapshot] = {}
        self.queues: dict[str, asyncio.Queue[SseEnvelope]] = {}

    def create_job(self, text: str) -> str:
        job_id = str(uuid4())
        self.jobs[job_id] = JobSnapshot(
            job_id=job_id,
            status="queued",
            created_at=datetime.utcnow(),
            agents=build_agent_cards(),
        )
        self.queues[job_id] = asyncio.Queue()
        asyncio.create_task(self._run_job(job_id, text))
        return job_id

    def get_job(self, job_id: str) -> JobSnapshot | None:
        return self.jobs.get(job_id)

    async def _publish(self, job_id: str, event: str, data: dict) -> None:
        await self.queues[job_id].put(SseEnvelope(event=event, data=data))

    def _set_agent_status(self, agents: list[AgentCard], key: str, status: AgentStatus, summary: str | None = None) -> list[AgentCard]:
        for agent in agents:
            if agent.key == key:
                agent.status = status
                agent.summary = summary
        return agents

    async def _run_job(self, job_id: str, text: str) -> None:
        snapshot = self.jobs[job_id]
        snapshot.status = "running"
        loop = asyncio.get_running_loop()
        agent_started_at: dict[str, float] = {}

        async def emit_start(agent_key: str) -> None:
            card = next(card for card in snapshot.agents if card.key == agent_key)
            agent_started_at[agent_key] = perf_counter()
            self._set_agent_status(snapshot.agents, agent_key, AgentStatus.RUNNING, card.description)
            await self._publish(
                job_id,
                "agent_started",
                {"agent": agent_key, "status": AgentStatus.RUNNING.value, "agents": [item.model_dump() for item in snapshot.agents]},
            )

        async def emit_result(agent_key: str, status: str, payload: dict) -> None:
            card = next(card for card in snapshot.agents if card.key == agent_key)
            mapped_status = AgentStatus.FLAGGED if status == "flagged" else AgentStatus.DONE
            elapsed = perf_counter() - agent_started_at.get(agent_key, perf_counter())
            summary = f"{card.description}，耗時 {elapsed:.1f} 秒"
            self._set_agent_status(snapshot.agents, agent_key, mapped_status, summary)
            await self._publish(
                job_id,
                "agent_result",
                {"agent": agent_key, "status": mapped_status.value, "payload": payload, "agents": [item.model_dump() for item in snapshot.agents]},
            )

        def emit_start_sync(agent_key: str) -> None:
            asyncio.run_coroutine_threadsafe(emit_start(agent_key), loop)

        def emit_result_sync(agent_key: str, status: str, payload: dict) -> None:
            asyncio.run_coroutine_threadsafe(emit_result(agent_key, status, payload), loop)

        workflow = build_workflow(emit_start_sync, emit_result_sync)

        @traceable(
            name="TruthCourt Analyze Job",
            run_type="chain",
            metadata={"app": "truthcourt-ai"},
            tags=["truthcourt", "analysis"],
        )
        def invoke_workflow(job_input: dict) -> dict:
            return workflow.invoke(job_input)

        try:
            await self._publish(job_id, "progress", {"status": snapshot.status, "agents": [item.model_dump() for item in snapshot.agents]})
            with tracing_context(
                enabled=settings.langsmith_tracing and bool(settings.langsmith_api_key),
                project_name=settings.langsmith_project,
                metadata={"job_id": job_id, "entrypoint": "api.analyze"},
                tags=["truthcourt", "langgraph"],
            ):
                result = await asyncio.to_thread(invoke_workflow, {"input_text": text})
            snapshot.report = result["report"]
            snapshot.status = "completed"
            await self._publish(job_id, "final_report", {"report": snapshot.report.model_dump(mode="json")})
        except Exception as exc:  # noqa: BLE001
            snapshot.status = "failed"
            snapshot.error = str(exc)
            await self._publish(job_id, "error", {"message": snapshot.error})
        finally:
            await self.queues[job_id].put(SseEnvelope(event="progress", data={"status": snapshot.status, "done": True}))

    async def stream(self, job_id: str) -> AsyncIterator[str]:
        queue = self.queues[job_id]
        while True:
            envelope = await queue.get()
            yield f"event: {envelope.event}\ndata: {envelope.model_dump_json()}\n\n"
            if envelope.event in {"final_report", "error"}:
                break
