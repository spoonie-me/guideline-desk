"""Write only into one folder. Local MCP servers run outside the sandbox, so we limit ourselves."""
import os
import tempfile
from pathlib import Path


def write_output(root: Path, filename: str, body: str) -> Path:
    """Write into root/out only. A symlinked folder or file is never followed."""
    out = root.resolve() / "out"
    if out.is_symlink():
        raise ValueError("'out' is a link. Remove it: output must stay in the demo folder")
    out.mkdir(exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=out, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(body)
    target = out / filename
    try:
        os.replace(temp, target)  # replaces a link itself, never what it points to
    except OSError:
        os.unlink(temp)
        raise
    return target
