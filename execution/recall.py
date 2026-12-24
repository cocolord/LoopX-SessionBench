#!/usr/bin/env python3
"""Solver-side CLI. Only the selected tool can read the history."""

import json
import socket
import sys

with socket.create_connection(("127.0.0.1", 7412), timeout=10) as stream:
    stream.sendall(json.dumps(sys.argv[1:]).encode())
    stream.shutdown(socket.SHUT_WR)
    result = json.load(stream.makefile(encoding="utf8"))
if not result["ok"]:
    sys.exit("recall failed or exceeded its per-call limits")
sys.stdout.write(result["output"])
