"""Prints the models your key can use, so you copy a real name into config.yaml."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "generateContent" in actions:
        print(m.name, "|", getattr(m, "display_name", ""))
