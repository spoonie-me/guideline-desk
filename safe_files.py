"""File access limited to one folder. Local MCP servers run outside the sandbox, so we limit ourselves."""
import os
import tempfile
from pathlib import Path

MAX_BYTES = 200_000
TEXT_TYPES = {".txt", ".md"}


def listing(root: Path):
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"folder not found: {root}. Check the RIGHT_NUMBER_DIR setting")
    return sorted(p.name for p in root.iterdir()
                  if p.is_file() and p.suffix.lower() in TEXT_TYPES and p.resolve().parent == root)


def read(root: Path, name: str) -> str:
    if name not in listing(root):
        raise ValueError(f"'{name}' is not a .txt or .md file in the folder. "
                         f"Use an exact name from this list, no path: {listing(root)}")
    path = root.expanduser().resolve() / name
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"'{name}' is larger than {MAX_BYTES} bytes")
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"'{name}' is not UTF-8 text. Save it as UTF-8") from exc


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
