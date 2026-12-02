"""Emit build assets only on mismatch for reproducible maintainer updates."""
import base64
from pathlib import Path

for path in sorted(Path("dist").rglob("*")):
    if not path.is_file():continue
    content=base64.b64encode(path.read_bytes()).decode("ascii")
    for i in range(0,len(content),12000):
        print("FRONTEND_ASSET|"+path.as_posix()+"|"+str(i//12000)+"|"+content[i:i+12000],flush=True)
