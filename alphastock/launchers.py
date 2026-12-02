"""Installed desktop and headless entry points using the same local workspace."""
import argparse
import os
from pathlib import Path
import sys
import webbrowser

from . import cli
from .web import LocalHTTPServer, make_handler
from .workspace import Workspace


def default_workspace():
    home = Path.home()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "AlphaStock222" / "workspace"


def desktop():
    parser = argparse.ArgumentParser(prog="alphastock-desktop")
    parser.add_argument("--workspace", type=Path, default=default_workspace())
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--cne-url")
    parser.add_argument("--kronos-checkout")
    parser.add_argument("--model-dir")
    parser.add_argument("--llm-endpoint")
    parser.add_argument("--llm-model")
    parser.add_argument("--deepseek-mode", choices=["fast","deep"],default="fast")
    config = parser.parse_args()
    workspace = Workspace(config.workspace,cne_url=config.cne_url,kronos_checkout=config.kronos_checkout,
                          model_dir=config.model_dir,llm_endpoint=config.llm_endpoint,llm_model=config.llm_model,
                          deepseek_mode=config.deepseek_mode)
    with LocalHTTPServer(("127.0.0.1", config.port), make_handler(workspace)) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(url, flush=True)
        if not config.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


def agent():
    argv = sys.argv[1:]
    if not any(a == "--workspace" or a.startswith("--workspace=") for a in argv):
        argv += ["--workspace", str(default_workspace())]
    sys.argv[1:] = ["mcp", *argv]
    cli.main()
