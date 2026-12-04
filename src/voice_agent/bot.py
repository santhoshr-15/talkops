"""Server entrypoint: serves the agent over WebRTC and telephony through pipecat's runner.

    uv run python -m voice_agent.bot            # browser client at http://localhost:7860
                                                # telephony media streams at ws://localhost:7860/ws
"""

import asyncio
import json
import os
from pathlib import Path

import httpx
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pipecat.pipeline.runner import PipelineRunner
from pipecat.runner.types import RunnerArguments, WebSocketRunnerArguments
from pipecat.runner.utils import create_transport, parse_telephony_websocket
from pipecat.serializers.twilio import TwilioFrameSerializer
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport

from voice_agent import config
from voice_agent.booking_db import BookingDB
from voice_agent.events import subscribe, unsubscribe
from voice_agent.pipeline import build_task

WEB_INDEX_PATH = Path(__file__).resolve().parents[2] / "web" / "index.html"

TELEPHONY_RATE = 8000  # phone audio is 8 kHz mu-law on the wire


def _telephony() -> FastAPIWebsocketParams:
    # The runner attaches the provider's serializer once it has parsed the handshake.
    return FastAPIWebsocketParams(audio_in_enabled=True, audio_out_enabled=True)


transport_params = {
    "webrtc": lambda: TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    "telnyx": _telephony,
    "plivo": _telephony,
}


async def _create_transport(runner_args: RunnerArguments) -> BaseTransport:
    if isinstance(runner_args, WebSocketRunnerArguments) and runner_args.transport_type != "websocket":
        kind, call = await parse_telephony_websocket(runner_args.websocket)
        if kind == "twilio":
            # The runner's default Twilio setup demands API credentials for hang-up.
            # Hang up on the caller's behalf only when credentials are configured.
            sid, token = os.getenv("TWILIO_ACCOUNT_SID", ""), os.getenv("TWILIO_AUTH_TOKEN", "")
            serializer = TwilioFrameSerializer(
                stream_sid=call["stream_id"],
                call_sid=call["call_id"],
                account_sid=sid,
                auth_token=token,
                params=TwilioFrameSerializer.InputParams(auto_hang_up=bool(sid and token)),
            )
            params = _telephony()
            params.add_wav_header = False
            params.serializer = serializer
            return FastAPIWebsocketTransport(websocket=runner_args.websocket, params=params)
    return await create_transport(runner_args, transport_params)


async def bot(runner_args: RunnerArguments) -> None:
    transport = await _create_transport(runner_args)
    telephony = isinstance(runner_args, WebSocketRunnerArguments)
    task = build_task(transport, audio_rate=TELEPHONY_RATE if telephony else None)
    await PipelineRunner(handle_sigint=runner_args.handle_sigint).run(task)


def register_ui_routes(app) -> None:
    """Register TalkOps light-mode web UI, state API, and SSE telemetry stream."""

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return JSONResponse({"status": "ok"})

    @app.get("/readyz", include_in_schema=False)
    async def readyz():
        checks: dict[str, str] = {}
        ready = True

        try:
            db = BookingDB(config.BOOKING_DB_PATH)
            try:
                db._conn.execute("SELECT 1").fetchone()
                checks["sqlite"] = "ok"
            finally:
                db.close()
        except Exception as exc:
            ready = False
            checks["sqlite"] = f"error: {exc}"

        if config.LLM_PROVIDER == "ollama":
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    resp = await client.get(f"{config.OLLAMA_URL.rstrip('/')}/models")
                if resp.status_code < 400:
                    checks["ollama"] = "ok"
                else:
                    ready = False
                    checks["ollama"] = f"http {resp.status_code}"
            except Exception as exc:
                ready = False
                checks["ollama"] = f"unreachable: {exc}"
        else:
            checks["llm"] = config.LLM_PROVIDER

        status_code = 200 if ready else 503
        return JSONResponse(
            {"status": "ready" if ready else "degraded", "checks": checks},
            status_code=status_code,
        )

    @app.get("/", include_in_schema=False)
    async def ui_index():
        if WEB_INDEX_PATH.exists():
            return FileResponse(
                WEB_INDEX_PATH,
                media_type="text/html",
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return HTMLResponse("<h1>TalkOps</h1><p>web/index.html not found.</p>", status_code=404)

    @app.get("/api/state")
    async def api_state():
        db = BookingDB(config.BOOKING_DB_PATH)
        try:
            return JSONResponse(
                {
                    "tables": db.get_tables_with_status(),
                    "reservations": db.get_reservations(limit=30),
                    "audit_logs": db.get_audit_logs(limit=40),
                }
            )
        finally:
            db.close()

    @app.get("/api/events")
    async def api_events():
        async def event_stream():
            queue = subscribe()
            try:
                yield f"data: {json.dumps({'type': 'connected', 'data': {'status': 'ok'}})}\n\n"
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps(event)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                unsubscribe(queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )


if __name__ == "__main__":
    from pipecat.runner.run import app, main

    register_ui_routes(app)
    main()
