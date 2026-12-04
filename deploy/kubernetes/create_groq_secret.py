"""Copy the configured Groq key into the local cluster without printing it."""
import json
import argparse
import subprocess
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--namespace", default="screenshot-inbox")
args = parser.parse_args()
key = dotenv_values(root / "backend" / ".env").get("GROQ_API_KEY")
if not key:
    raise SystemExit("Configure GROQ_API_KEY in backend/.env first.")

secret = {
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": "groq-config", "namespace": args.namespace},
    "type": "Opaque",
    "stringData": {"GROQ_API_KEY": key},
}
subprocess.run(
    ["kubectl", "--context", "docker-desktop", "apply", "-f", "-"],
    input=json.dumps(secret), text=True, check=True,
)
