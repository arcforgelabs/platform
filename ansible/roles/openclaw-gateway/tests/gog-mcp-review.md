Review scope: local prototype for unattended, read-only gog MCP. Base: 62775bea.
Source: ../files/gog-mcp-launcher.py. Run from repo root:
python3 ansible/roles/openclaw-gateway/tests/test-gog-mcp-keyring.py
Requires gog 0.48.1. Disposable HOME and generated passphrase only; no Google traffic.

Review whether the launcher fails closed when token metadata exists but cannot be decrypted, preserves MCP stdin, restricts the account/client, and avoids credential disclosure. Negative controls exercise missing/wrong keys, not OS-user isolation. A production change still needs service UID isolation, administrator-owned executable, private credential provisioning, and authenticated caller wiring; this patch installs none of them. Neither write operations nor Contacts nor a live Google request are proven.
