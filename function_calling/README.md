# function_calling - README.md

A clean, minimal project that does:

- Forces a call to get_users_name first
- Forces a call to get_users_insurance second
- Each function lives in its own Python file
- Each function’s tool schema lives in its own JSON file
- main.py imports both the functions and the schemas and wires them up


# Installation & run

```
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...
python main.py
```
