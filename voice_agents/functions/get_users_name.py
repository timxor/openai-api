from typing import Dict, Optional

# In-memory store. In production, persist by stream_id/call_id to a DB.
SESSION_STATE: dict[str, dict] = {}

def get_users_name(
    first_name: str,
    last_name: str,
    stream_id: Optional[str] = None
) -> Dict:
    """
    Store caller's first/last name in memory. No lookups, no speech.
    The Realtime model asks the question and extracts fields; this function only saves.
    """
    key = stream_id or "default"
    SESSION_STATE.setdefault(key, {})
    SESSION_STATE[key]["first_name"] = first_name
    SESSION_STATE[key]["last_name"] = last_name

    speak_text = f"Thanks {first_name} {last_name}. I've recorded your name."
    return {
        "saved": True,
        "stream_id": key,
        "first_name": first_name,
        "last_name": last_name,
        "speak_text": speak_text  # The server will instruct the model to speak this.
    }
