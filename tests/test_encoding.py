import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).parent.parent)
PROBE = ("import sys; sys.path.insert(0, sys.argv[1]); import mcp_stdio; "
         "mcp_stdio.serve('p', {'echo': {'fn': lambda t: {'got': t}, 'description': 'd', "
         "'schema': {'type': 'object', 'properties': {'t': {'type': 'string'}}, 'required': ['t']}}})")


class WindowsEncoding(unittest.TestCase):
    def test_utf8_survives_a_windows_code_page(self):
        text = "M\u00fcller \u2013 \u05de\u05d7\u05e7\u05e8"
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "echo", "arguments": {"t": text}}}
        run = subprocess.run([sys.executable, "-c", PROBE, ROOT],
                             input=(json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"),
                             capture_output=True, check=True, timeout=30,
                             env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        reply = json.loads(run.stdout.decode("utf-8"))
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["got"], text)


if __name__ == "__main__":
    unittest.main()
