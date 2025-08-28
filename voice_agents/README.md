# voice_agents - README.md

- speech-to-speech voice agent

A clean, minimal project that does:
- Forces a call to get_users_name first
- Forces a call to get_users_insurance second
- Each function lives in its own Python file
- Each function’s tool schema lives in its own JSON file
- main.py imports both the functions and the schemas and wires them up

- docs: https://platform.openai.com/docs/guides/voice-agents?voice-agent-architecture=speech-to-speech

# Installation & run

```
export OPENAI_API_KEY=sk-...
export PUBLIC_HOST=timxor.ngrok.io
python -m venv .venv
source .venv/bin/activate
python -m pip install -U -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8080 --reload
ngrok http --url=timxor.ngrok.io 8080
```

# Twilio configuration

My Twilio phone number: 872-335-4559

My Twilio voice webhook: https://timxor.ngrok.io/incoming-call

Twilio: Point your phone number’s Voice webhook to https://your.public.host/incoming-call.

Twilio number voice configuration: https://console.twilio.com/us1/develop/phone-numbers/manage/incoming/PN3a1f292d0ae6099cbda251ad19817f19/configure

# Ngrok configuration

My Ngrok local development reverse proxy for the voice webhook: https://timxor.ngrok.io/incoming-call

Start ngrok:
```
ngrok http --url=timxor.ngrok.io 8080
```

Verify ngrok redirect is working:
[https://timxor.ngrok.io/incoming-call](https://timxor.ngrok.io/incoming-call)
