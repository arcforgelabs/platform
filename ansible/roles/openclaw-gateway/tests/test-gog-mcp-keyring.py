"""Offline integration test. Uses an installed gog and only disposable data."""
import json, os, runpy, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
launcher = Path(__file__).resolve().parents[1]/"files/gog-mcp-launcher.py"
binary = shutil.which("gog")
assert binary
email = "fixture@example.invalid"
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)/"home"
    home.mkdir()
    password = secrets.token_hex(32)
    credential = Path(tmp)/"gog-keyring"
    credential.touch(mode=0o600)
    credential.write_text(password)
    base = {"HOME":str(home),"PATH":"/usr/bin:/bin","GOG_KEYRING_BACKEND":"file"}
    env = dict(base, GOG_KEYRING_PASSWORD=password)
    args = [binary,"--client","internal","--no-input"]
    subprocess.run(args+["auth","import","--email",email,"--refresh-token-stdin","--services","calendar"],
                   input="fixture-not-a-google-token",text=True,env=env,check=True,capture_output=True)
    for control in [base,dict(base,GOG_KEYRING_PASSWORD="wrong")]:
        failure=subprocess.run(args+["auth","list"],env=control,stdin=subprocess.DEVNULL,capture_output=True)
        assert b"read token" in failure.stderr and b"calendar" not in failure.stdout
    # Same launcher logic, with fixture paths substituted rather than live paths.
    invocation = "from pathlib import Path; import sys,runpy; runpy.run_path(sys.argv[1])['launch'](sys.argv[2],Path(sys.argv[3]),sys.argv[4],Path(sys.argv[5]))"
    req={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}
    wrong = Path(tmp)/"wrong"
    wrong.write_text("incorrect-fixture-passphrase")
    for cred in [wrong, Path(tmp)/"missing"]:
        rejected = subprocess.run([sys.executable,"-I","-c",invocation,str(launcher),binary,str(home),email,str(cred)],
                                  env=base,input=json.dumps(req)+"\n",text=True,capture_output=True,timeout=15)
        assert rejected.returncode and not rejected.stdout
        assert all(value not in rejected.stderr for value in (email,password,"incorrect-fixture-passphrase"))
    run=subprocess.run([sys.executable,"-I","-c",invocation,str(launcher),binary,str(home),email,str(credential)],
                       env=base,input=json.dumps(req)+"\n",text=True,capture_output=True,timeout=15,check=True)
    assert "serverInfo" in json.loads(run.stdout)["result"]
    print("PASS: no credential and wrong credential denied; launcher decrypted fixture account offline and initialized MCP")
