import os
import json
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional

from dotenv import load_dotenv
from websockets.asyncio.client import connect
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import PlainTextResponse
from twilio.twiml.voice_response import VoiceResponse

# -----------------------------------------------------------------------------
# Environment / Config
# -----------------------------------------------------------------------------
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY is required")

PUBLIC_HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8080))
VOICE = 'alloy'
TEMPERATURE = 0.8

DEBUG_EVENTS = os.getenv("DEBUG_EVENTS", "0") == "1"

# Choose your realtime model (ensure your account has access)
OPENAI_REALTIME_URL = "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview"

# Twilio sends 8kHz μ-law by default; we mirror that here.
INPUT_AUDIO_FORMAT = "g711_ulaw"
OUTPUT_AUDIO_FORMAT = "g711_ulaw"

# -----------------------------------------------------------------------------
# Load function schemas
# -----------------------------------------------------------------------------
def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

ROOT = Path(__file__).parent
SCHEMAS_DIR = ROOT / "schemas"

TOOLS = [
    {"type": "function", "function": load_json(SCHEMAS_DIR / "get_users_name.json")},
    {"type": "function", "function": load_json(SCHEMAS_DIR / "get_users_insurance.json")},
]

# -----------------------------------------------------------------------------
# Import tool implementations
# -----------------------------------------------------------------------------
from functions.get_users_name import get_users_name, SESSION_STATE as NAME_STATE
from functions.get_users_insurance import get_users_insurance, SESSION_STATE as INS_STATE

TOOL_IMPLS = {
    "get_users_name": get_users_name,
    "get_users_insurance": get_users_insurance,
}

# -----------------------------------------------------------------------------
# Per-call server state (sequencing flags by stream_id)
# -----------------------------------------------------------------------------
CALL_FLAGS: Dict[str, Dict[str, bool]] = {}


def _flags(stream_id: str) -> Dict[str, bool]:
    if stream_id not in CALL_FLAGS:
        CALL_FLAGS[stream_id] = {"name_done": False, "insurance_done": False}
    return CALL_FLAGS[stream_id]


# -----------------------------------------------------------------------------
# FastAPI app
# -----------------------------------------------------------------------------
app = FastAPI()


@app.post("/incoming-call")
async def incoming_call(_: Request):
    resp = VoiceResponse()
    resp.say(
        "Hi, this is the intake assistant. One moment while I connect you.",
        voice="Polly.Matthew",  # or a Twilio Standard voice
    )
    with resp.connect() as c:
        c.stream(url=f"wss://{PUBLIC_HOST}/media-stream")
    return PlainTextResponse(str(resp), media_type="application/xml")


@app.websocket("/media-stream")
async def media_stream(twilio_ws: WebSocket):
    await twilio_ws.accept()

    # Initialize first; set after Twilio 'start'
    stream_id = "default"

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "OpenAI-Beta": "realtime=v1",
    }

    # websockets 15.x
    async with connect(
        OPENAI_REALTIME_URL,
        additional_headers=headers,
        # you can set ping_interval / max_size if needed
    ) as openai_ws:

        # Realtime session setup
        await openai_ws.send(json.dumps({
            "type": "session.update",
            "session": {
                "voice": VOICE,
                "modalities": ["audio", "text"],
                "turn_detection": {"type": "server_vad"},
                "input_audio_format": INPUT_AUDIO_FORMAT,
                "output_audio_format": OUTPUT_AUDIO_FORMAT,
                "temperature": TEMPERATURE,
                "tools": TOOLS,
                "instructions": (
                    "You are a concise medical intake assistant. "
                    "Do not speak confirmations on your own after calling tools; "
                    "the server will send a response.create with exact text to speak. "
                    "When asking questions, wait for the user's reply, extract fields, "
                    "then call the appropriate function with structured arguments."
                ),
            }
        }))

        # Start relay task from OpenAI -> Twilio
        relay_task = asyncio.create_task(
            relay_openai_to_twilio(openai_ws, twilio_ws, lambda: stream_id)
        )

        try:
            while True:
                raw = await twilio_ws.receive_text()
                msg = json.loads(raw)
                ev = msg.get("event")

                if DEBUG_EVENTS:
                    print("TWILIO EVT:", ev, list(msg.keys()))

                if ev == "start":
                    stream_id = msg.get("start", {}).get("streamSid") or "default"
                    _flags(stream_id)

                    # Prime instructions that refer to this stream
                    await openai_ws.send(json.dumps({
                        "type": "session.update",
                        "session": {
                            "instructions": (
                                f"When calling tools, include stream_id='{stream_id}'. "
                                "First, ask for first and last name, wait, extract, then call get_users_name. "
                                "Next, ask for insurance details, wait, extract, then call get_users_insurance."
                            )
                        }
                    }))

                    # Kick off greeting / Step 1
                    await openai_ws.send(json.dumps({
                        "type": "response.create",
                        "response": {
                            "modalities": ["audio", "text"],
                            "instructions": (
                                "Say: 'Hi, what is your first and last name?' "
                                "Wait for the caller. Extract first_name and last_name. "
                                "Then call get_users_name with { first_name, last_name, stream_id }."
                            ),
                            "metadata": {"phase": "collect_name"}
                        }
                    }))

                elif ev == "media":
                    await openai_ws.send(json.dumps({
                        "type": "input_audio_buffer.append",
                        "audio": msg["media"]["payload"],
                    }))
                    # Committing each chunk is simple; you can batch based on VAD
                    await openai_ws.send(json.dumps({"type": "input_audio_buffer.commit"}))

                elif ev == "stop":
                    break

        finally:
            relay_task.cancel()


# -----------------------------------------------------------------------------
# OpenAI -> Twilio relay (audio + tool calls)
# -----------------------------------------------------------------------------
async def relay_openai_to_twilio(openai_ws, twilio_ws: WebSocket, get_stream_id):
    try:
        async for raw in openai_ws:
            evt = json.loads(raw)
            t = evt.get("type")

            if DEBUG_EVENTS:
                # These will show you exactly what Realtime is emitting
                print("OPENAI EVT:", t, list(evt.keys()))

            if t == "response.audio.delta":
                stream_sid = get_stream_id()
                if not stream_sid or stream_sid == "default":
                    continue  # wait until start arrives

                await twilio_ws.send_text(json.dumps({
                    "event": "media",
                    "streamSid": stream_sid,
                    "media": {"payload": evt["delta"]},
                }))

            elif t == "response.output_tool_call":
                await handle_tool_call(openai_ws, evt, get_stream_id())

            # You can add more branches here if your model emits different tool-call
            # event shapes (e.g., streaming function-call args).

    except asyncio.CancelledError:
        return


# -----------------------------------------------------------------------------
# Tool call handler — Pattern A (server-driven speech)
# -----------------------------------------------------------------------------
async def handle_tool_call(openai_ws, evt: Dict[str, Any], stream_id: Optional[str]):
    """
    Executes the tool, submits tool_outputs, then immediately asks the model to
    speak the tool's `speak_text`. Also sequences the next step.
    """
    call_id = evt["id"]
    tool_name = evt["name"]
    args = json.loads(evt.get("arguments", "{}"))

    # Ensure the tool has a stream_id key for consistent state
    if stream_id and "stream_id" not in args:
        args["stream_id"] = stream_id
    key = args.get("stream_id", "default")

    impl = TOOL_IMPLS.get(tool_name)
    out = {"error": f"Unknown tool '{tool_name}'."} if not impl else impl(**args)

    # Submit tool output back to Realtime
    await openai_ws.send(json.dumps({
        "type": "tool_outputs.submit",
        "tool_outputs": [{
            "tool_call_id": call_id,
            "output": out,
        }]
    }))

    # If tool returned speak_text, instruct the model to say it now
    speak_text = out.get("speak_text")
    if speak_text:
        await openai_ws.send(json.dumps({
            "type": "response.create",
            "response": {
                "modalities": ["audio", "text"],
                "instructions": f"Speak this verbatim, then pause for the user: {speak_text}",
            }
        }))

    # Sequencing: after name is saved, ask for insurance.
    flags = _flags(key)
    if tool_name == "get_users_name" and not flags["name_done"]:
        flags["name_done"] = True
        await openai_ws.send(json.dumps({
            "type": "response.create",
            "response": {
                "modalities": ["audio", "text"],
                "instructions": (
                    "Now say: 'Which health insurance do you have?' "
                    "Wait for the caller. Extract 'carrier' (required) and any 'plan' and 'member_id'. "
                    "Then call get_users_insurance with { carrier, plan (if provided), member_id (if provided), stream_id }."
                ),
                "metadata": {"phase": "collect_insurance"},
            }
        }))
        return

    # After insurance is saved, issue a brief final summary (server-driven)
    if tool_name == "get_users_insurance" and not flags["insurance_done"]:
        flags["insurance_done"] = True

        # Pull current session state from both tools for summary
        name = NAME_STATE.get(key, {})
        ins = INS_STATE.get(key, {})

        full_name = f"{name.get('first_name','')} {name.get('last_name','')}".strip()
        carrier = ins.get("carrier") or "Unknown"
        plan = ins.get("plan")
        member_id = ins.get("member_id")

        summary = f"Summary: {full_name or 'Name unavailable'}, insurance {carrier}"
        if plan:
            summary += f", plan {plan}"
        if member_id:
            summary += f", member ID {member_id}"
        summary += ". Thank you. We’ll follow up shortly. Goodbye."

        await openai_ws.send(json.dumps({
            "type": "response.create",
            "response": {
                "modalities": ["audio", "text"],
                "instructions": f"Speak this verbatim and then end: {summary}",
            }
        }))


# -----------------------------------------------------------------------------
# Run
# -----------------------------------------------------------------------------
# Start with: uvicorn main:app --host 0.0.0.0 --port 8080
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
