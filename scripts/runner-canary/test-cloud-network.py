"""Network-isolated lifecycle checks, fake identity and clients only."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import cloud_network as network


def exercise(lane, fault=""):
    name = "writer-" + lane + "-example"
    clients = {k: "A"*17 + "-" + str(i)*17 for i,k in enumerate(
        ("requester", "verifier", "publisher", "cleanup", "inspector"))}
    mapping = json.dumps(dict(project="arcforge-runner-2059", tag=network.TAG,
                              scope="auth_keys", issuer="https://accounts.google.com",
                              client=clients)).encode()
    calls = []

    def run(sock, args, **kwargs):
        assert str(sock).startswith("/tmp/") and sock.name == "tailscaled.sock"
        calls.append(args[0])
        if args[0] == "up":
            assert "--advertise-tags=tag:writer-signers" in args and "--shields-up" in args
            assert "--client-id="+clients[lane]+"?ephemeral=true&preauthorized=true" in args
            assert "--audience=api.tailscale.com/"+clients[lane] in args
            if fault == "join":
                raise RuntimeError()
        if args[0] == "status":
            return dict(BackendState="Running", MagicDNSSuffix="tail652898.ts.net",
                        Self=dict(Online=True, Tags=[] if fault=="tag" else [network.TAG],
                                  HostName=name, ID="A"*17))
        if args[0] == "logout" and fault == "logout":
            raise RuntimeError()

    with tempfile.TemporaryDirectory() as root:
        config=Path(root)/"public.json"
        config.write_bytes(mapping)
        with patch.object(network, "CLIENTS", config), patch.object(network,"_cmd", run), \
                patch.object(network, "_identity") as identity, patch.object(Path, "is_socket", return_value=True), \
                patch.object(network.subprocess, "Popen") as start, \
                patch.dict(os.environ, {"CLOUD_RUN_EXECUTION": name}, clear=True):
            start.return_value.poll.return_value = None
            try:
                with network.connected(lane, "" if fault=="pin" else hashlib.sha256(mapping).hexdigest()) as node:
                    assert node == "A"*17
                    calls.append("use")
                    if fault == "use":
                        raise RuntimeError()
            except RuntimeError:
                assert fault
            else:
                assert not fault
            identity.assert_called_once_with(lane)
            if fault=="pin":
                start.assert_not_called()
                assert not calls
                return
            assert "--state=mem:" in start.call_args.args[0]
            assert "--outbound-http-proxy-listen=127.0.0.1:1055" in start.call_args.args[0]
            start.return_value.terminate.assert_called_once()
            assert calls == ["up"] + ([] if fault=="join" else ["status"]) + (
                [] if fault in ("join","tag") else ["use"]) + ["logout"]


if __name__ == "__main__":
    for lane in ("requester","verifier","publisher","cleanup","inspector"):
        exercise(lane)
    for fault in ("pin","tag","join","use","logout"):
        exercise("cleanup",fault)
    print("Isolated membership and cleanup checks passed.")
