"""A real server for test_1fl: lex-app's ASGI layer under uvicorn, with one large staged file and its link.

Run by ``test_1fl_ui_workspace_real_server`` as its own process, never collected by pytest. It stages
``argv[1]`` MB into anna's area of a workspace (from an iterator of 1 MB chunks, so the staging itself never
holds the file), issues a link to it, and answers as anna only for a request carrying the header
``X-Lex-1fl`` with the secret it reads as the first line of its standard input (the owner check itself is test_1fg's).
It prints one line,
``READY <port> <link path>``, and serves on 127.0.0.1 until it is killed.
"""

from __future__ import annotations

import hmac
import socket
import sys

HEADER = "x-lex-1fl"


def main() -> None:
    import django

    django.setup()

    import uvicorn
    from starlette.applications import Starlette

    from lex import ui
    from lex.lex_app.reflex import session
    from lex.lex_app.reflex.ui import workspace

    megabytes = int(sys.argv[1])
    secret = sys.stdin.readline().strip().encode()
    tool = ui.workspace("tool-1fl", max_mb=megabytes + 100)
    area = workspace.reach_for(tool, tab="t1", owner="anna")
    block = bytes(range(256)) * (workspace.CHUNK // 256)
    handle = area.stage_file("big.bin", (block for _ in range(megabytes)))
    link = workspace.issue_link(handle)

    async def who(request) -> str:
        given = (request.headers.get(HEADER) or "").encode()
        return "anna" if given and hmac.compare_digest(given, secret) else ""

    session._request_principal = who

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)                 # a request sent once READY is printed waits for uvicorn
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(session.transformer(Starlette()), log_level="warning",
                                           lifespan="off", access_log=False))
    print(f"READY {port} {link}", flush=True)
    server.run(sockets=[sock])


if __name__ == "__main__":
    main()
