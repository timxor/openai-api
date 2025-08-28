# functions/get_users_insurance.py
from typing import Dict

def get_users_insurance(user_id: str) -> Dict:
    """
    Demo implementation. In real life, call your insurance service.
    """
    sample = {
        "abc123": {
            "carrier": "Blue Cross Blue Shield",
            "member_id": "BCBS-998877",
            "plan": "PPO Gold",
            "copay_primary": 20,
        }
    }
    record = sample.get(user_id, {
        "carrier": "Unknown",
        "member_id": None,
        "plan": None,
        "copay_primary": None
    })
    return {"user_id": user_id, **record}
