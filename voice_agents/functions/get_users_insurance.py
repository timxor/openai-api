from typing import Dict, Optional

# In-memory store. In production, persist by stream_id/call_id to a DB.
SESSION_STATE: dict[str, dict] = {}

def get_users_insurance(
    carrier: str,
    plan: Optional[str] = None,
    member_id: Optional[str] = None,
    stream_id: Optional[str] = None
) -> Dict:
    """
    Store caller's insurance details in memory. No lookups, no speech.
    The Realtime model asks the question and extracts fields; this function only saves.
    """
    key = stream_id or "default"
    SESSION_STATE.setdefault(key, {})
    SESSION_STATE[key]["carrier"] = carrier
    if plan:
        SESSION_STATE[key]["plan"] = plan
    if member_id:
        SESSION_STATE[key]["member_id"] = member_id

    parts = [f"Thanks. I've saved your {carrier} insurance"]
    if plan:
        parts.append(f"with the {plan} plan")
    if member_id:
        parts.append(f"and member ID {member_id}")
    speak_text = " ".join(parts) + "."

    return {
        "saved": True,
        "stream_id": key,
        "carrier": carrier,
        "plan": plan,
        "member_id": member_id,
        "speak_text": speak_text  # The server will instruct the model to speak this.
    }
