# functions/get_users_name.py
from typing import Dict

def get_users_name(user_id: str) -> Dict:
    """
    Demo implementation. In real life, query your DB/CRM.
    """
    # Pretend-lookup by user_id
    sample = {
        "abc123": {"first_name": "Tim", "last_name": "Siwula"}
    }
    record = sample.get(user_id, {"first_name": "Unknown", "last_name": "User"})
    return {
        "user_id": user_id,
        "full_name": f"{record['first_name']} {record['last_name']}".strip()
    }
