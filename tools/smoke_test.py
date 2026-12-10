"""Try Guideline Desk without Portable Computer: starts server.py and plays the model's part on the made-up sample.
The picks are made by this script, so this shows the code, not what a model would choose."""
import json
import os
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "server.py"


def call(name, arguments):
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}]
    env = {k: v for k, v in os.environ.items() if k != "GUIDELINE_DESK_DIR"}
    done = subprocess.run([sys.executable, str(SERVER)], input="".join(json.dumps(m) + "\n" for m in messages),
                          capture_output=True, encoding="utf-8", timeout=60, env=env)
    reply = json.loads(done.stdout.splitlines()[-1])["result"]
    if reply["isError"]:
        sys.exit(reply["content"][0]["text"])
    return json.loads(reply["content"][0]["text"])


hit = "When is the first follow-up visit after birth?"
first = call("find_passages", {"question": hit})["passages"]
picks = [{"id": p["id"], "role": "ANSWERS"} for p in first if "first follow-up visit" in p["text"]]
for question, chosen in ((hit, picks), ("What vaccine does the mother need before travel?", [])):
    out = call("answer_with_quotes", {"question": question, "picks": chosen})
    print(out["result"], "|", question)
    for quote in out["quotes"]:
        print("   ", quote["text"])
    print("    Report:", out["report_saved_to"])
