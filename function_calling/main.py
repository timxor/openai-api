import os, json
from pathlib import Path
from openai import OpenAI

# --- 0) Setup ----------------------------------------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)
MODEL = "gpt-4.1-mini"

# --- 1) Import tool implementations -----------------------------------------
from functions.get_users_name import get_users_name
from functions.get_users_insurance import get_users_insurance

# Map tool/function names to Python callables
TOOL_IMPLS = {
    "get_users_name": get_users_name,
    "get_users_insurance": get_users_insurance,
}

# --- 2) Load tool schemas (JSON) and wrap into "tools" list ------------------
def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

SCHEMAS_DIR = Path(__file__).parent / "schemas"

get_users_name_schema = load_json(SCHEMAS_DIR / "get_users_name.json")
get_users_insurance_schema = load_json(SCHEMAS_DIR / "get_users_insurance.json")

tools = [
    {"type": "function", "function": get_users_name_schema},
    {"type": "function", "function": get_users_insurance_schema},
]

# --- 3) Helpers --------------------------------------------------------------
def run_forced_tool_call(messages: list, tool_name: str) -> list:
    """
    Force the model to call a single tool by name, execute it,
    append the tool result, and return the updated messages.
    """
    forced_choice = {
        "type": "function",
        "function": {"name": tool_name}
    }

    # Ask the model; force the tool
    resp = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=tools,
        tool_choice=forced_choice
    )

    msg = resp.choices[0].message

    # Append the assistant message that carries the tool call
    messages.append({
        "role": "assistant",
        "content": None,
        "tool_calls": msg.tool_calls
    })

    # Execute all tool calls (usually just one)
    if msg.tool_calls:
        for tc in msg.tool_calls:
            name = tc.function.name
            args = json.loads(tc.function.arguments or "{}")
            impl = TOOL_IMPLS.get(name)

            if not impl:
                result = {"error": f"No implementation found for tool '{name}'."}
            else:
                result = impl(**args)

            # Append the tool result back to the conversation
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "name": name,
                "content": json.dumps(result)
            })

    return messages

def final_answer(messages: list) -> str:
    """
    After tools have been called, let the model compose the final user-facing answer.
    """
    resp = client.chat.completions.create(
        model=MODEL,
        messages=messages
    )
    return resp.choices[0].message.content

# --- 4) Main flow ------------------------------------------------------------
if __name__ == "__main__":
    # Provide enough context so the model can fill tool arguments deterministically.
    # We’ll have the tools expect a "user_id".
    messages = [
        {"role": "system", "content": "You are a concise assistant. If you call tools, use user_id 'abc123'."},
        {"role": "user", "content": "Please summarize the user's name and insurance."}
    ]

    # FIRST: force get_users_name
    messages = run_forced_tool_call(messages, tool_name="get_users_name")

    # SECOND: force get_users_insurance
    messages = run_forced_tool_call(messages, tool_name="get_users_insurance")

    # Let the model produce the final natural-language response
    answer = final_answer(messages)
    print(answer)
