"""Run the gateway tool tasks against an empty tools directory without installing anything."""
import hashlib
import http.server
import json
import subprocess
import tempfile
import threading
from pathlib import Path


class Downloads(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.server.requests.append((self.command, self.path))
        self.send_response(404 if self.path == "/missing" else 200)
        self.end_headers()

    def do_GET(self):
        self.server.requests.append((self.command, self.path))
        self.send_error(405)


def preview(root, server, names, expected):
    server.requests.clear()
    tools = []
    for name in names:
        value = dict(version="1", url=f"http://127.0.0.1:{server.server_port}/{name}",
                     sha256=hashlib.sha256(b"fixture").hexdigest())
        if name.endswith(".tgz"):
            value["files"] = ["bao"]
        tools.append(dict(key=name.split(".")[0], value=value))
    tasks = Path(__file__).resolve().parents[1] / "tasks/tools.yml"
    play = dict(hosts="localhost", connection="local", gather_facts=False,
                vars={"platform_tools_dir": str(root / "tools")},
                tasks=[dict(include_tasks=str(tasks), loop=tools, loop_control={"loop_var": "platform_tool"})])
    (root / "play.json").write_text(json.dumps([play]))
    run = subprocess.run(["ansible-playbook", "-i", "localhost,", "--check", "play.json"],
                         cwd=root, text=True, capture_output=True, timeout=60)
    assert run.returncode == expected, run.stdout + run.stderr
    assert server.requests == [("HEAD", "/" + name) for name in names], server.requests
    assert not (root / "tools").exists()
    if expected:
        assert "404" in run.stdout, run.stdout
    else:
        assert "changed=2 " in run.stdout and "ignored=0" in run.stdout, run.stdout


with tempfile.TemporaryDirectory() as directory, http.server.HTTPServer(("127.0.0.1", 0), Downloads) as service:
    service.requests = []
    threading.Thread(target=service.serve_forever, daemon=True).start()
    try:
        preview(Path(directory), service, ["bao.tgz", "standalone"], 0)
        preview(Path(directory), service, ["missing"], 2)
    finally:
        service.shutdown()
