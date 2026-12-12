# Cato's Inkling recovery kit

This kit recreates Cato's local inference setup on an x86-64 Windows PC with WSL2 and a comparable NVIDIA GPU. It uses the exact OpenClaw runtime from this machine and installs 3-bit Inkling as the default model. The browser Control UI is served locally on port 18789.

| Component | Pinned setting |
|---|---|
| OpenClaw | 2026.12.4, commit `ba32dcf`, bundled in this kit |
| Ollama | 0.40.21, Linux AMD64, checksum checked before extraction |
| Inkling 2 Mini | Unsloth `UD-Q3_K_XL`, native Inkling renderer and parser |
| GPU | Two 131,072-token slots, 8-bit KV cache, Flash Attention |
| Prompt processing | Batch 512, 15-minute keep-alive, six-minute Ollama response timeout |
| Context engine | Martian Engineering Lossless Claw 1.3.0 from ClawHub |

## Clean build on another PC

1. Install the Windows NVIDIA driver and WSL2 Ubuntu. This PC uses Ubuntu 26.04.1 LTS. Set `[boot]` and `systemd=true` in Ubuntu's `/etc/wsl.conf` if needed, then restart that distribution. Check that `/usr/lib/wsl/lib/nvidia-smi` can see the GPU from Ubuntu. [Microsoft WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)
2. Clone the private Platform repository and download the [Cato runtime archive](https://github.com/arcforgelabs/platform/releases/tag/cato-inkling-runtime-2026.12.4-v1) into `scripts/workstation/cato-inkling` next to `SHA256SUMS`. Keep the archive filename as published. In Ubuntu, install `curl`, `zstd`, `python3`, `iproute2`, and `ca-certificates` with your package manager if missing. Use a fresh distribution or one without the two Cato service users and ports 11434 and 18789.
3. From the kit directory inside Ubuntu, run the check and installer. Allow at least 45 GiB free in the Ubuntu distribution for both the download cache and the installed model and runtimes. If C: is tight, place the WSL distribution on a larger Windows drive before installation.

   ```bash
   bash ./install.sh --check
   sudo bash ./install.sh
   ```

4. Verify a reply through the Gateway.

   ```bash
   sudo -H -u arcforge-local-pilot /home/arcforge-local-pilot/.local/bin/openclaw \
     agent --session-key agent:main:inkling-recovery-smoke \
     --model ollama/inkling-2-mini:q3_k_xl --thinking off \
     --message 'Do not use tools. Reply with only INKLING READY.'
   ```

5. Open the local Control UI or connect the Arc Forge desktop app to this Gateway. The installer generates a new local credential. Pair the replacement desktop with the Gateway using its normal pairing flow. Arc Forge fleet enrollment and remote access are separate host setup steps if you use them. [OpenClaw pairing](https://docs.openclaw.ai/channels/pairing)

The installer downloads the exact model and Ollama runtime and checks SHA-256. Keep a private copy of `/var/cache/arcforge-cato-inkling` off-PC to reuse the verified downloads. The installed services have their own copies and can run after the cache is cleared. The kit includes the Gateway runtime. The Arc Forge desktop client can be installed separately from your normal distribution channel.

If setup fails after creating the service users, check the failing command and
the service journals. Retry with a fresh Ubuntu distribution. If you copy the cache into the new
distribution, keep it root-owned with mode `0700`. The installer rechecks it. Stop the failed distribution before starting the new
one so it releases the localhost ports. Keep any existing Cato state until you
have a verified backup.

If the loopback Gateway credential is exposed or due for rotation, stop the
Gateway, write a newly generated token to `gateway.auth.token` as the Cato service
user, and restart it. Keep the value in the service user's restricted config
and re-pair clients if prompted.

## Back up and recover Cato's identity and chats

Create an encrypted snapshot on the original Ubuntu host. Install `age` and
`age-plugin-yubikey` and use a Platform checkout that the Cato service user can
read. The helper verifies the OpenClaw backup and takes a consistent SQLite
snapshot of the Lossless Claw database. It encrypts the bundle to the three
[workstation YubiKeys](../secrets/age-recipients/README.md).

```bash
sudo -H -u arcforge-local-pilot bash scripts/workstation/cato-inkling/backup.sh
```

Copy the resulting `.tar.gz.age` file from the printed path to private off-machine
storage. Keep the encrypted backup out of GitHub. Take a fresh backup after
important changes to Cato's memory.

On the replacement PC, run the clean install first. In a private staging
directory, decrypt the bundle using an age identity for one of the three YubiKeys
and verify the extracted files.

```bash
umask 077
mkdir cato-staging
age --decrypt --identity /path/to/yubikey-identity.txt /path/to/cato-backup.tar.gz.age \
  | tar -xz -C cato-staging
(cd cato-staging && sha256sum --check SHA256SUMS)
```

Copy the verified archive into a private directory owned by the service user,
then extract it there. Replace `ARCHIVE.tar.gz` with the verified archive name.

```bash
restore_dir=$(sudo -H -u arcforge-local-pilot mktemp -d /home/arcforge-local-pilot/restore.XXXXXXXX)
sudo install -o arcforge-local-pilot -g arcforge-local-pilot -m 0600 \
  "$PWD/cato-staging/ARCHIVE.tar.gz" "$restore_dir/openclaw.tar.gz"
sudo -H -u arcforge-local-pilot /home/arcforge-local-pilot/.local/bin/openclaw \
  backup restore "$restore_dir/openclaw.tar.gz" --target "$restore_dir/extracted"
```

Use the manifest to locate the recovered workspace. Stop
`arcforge-local-gateway-pilot.service` before copying selected workspace files,
such as `SOUL.md`, `IDENTITY.md`, `MEMORY.md`, the profile image and memory files.
Keep the clean install's Gateway config, device identity and sign-in state.
Review any recovered instructions before copying them. Pair the desktop app and
enroll the replacement host afresh if it needs to appear in the fleet.

For Lossless history, retain the fresh database as a rollback, then install the
verified standalone snapshot at `.openclaw/lcm.db` as the service user with file
mode `0600`. Move any existing `lcm.db-wal` and `lcm.db-shm` with the fresh
database before placing the snapshot. Start the Gateway and check a normal
reply, the restored identity and access to previous context. Visible chat
sessions have separate OpenClaw state. Verify their recovery from staging
before copying session state into the new instance.

## Verification scope

The archive checksum, runtime version and generated config are checked by
`install.sh --check`. The pilot ran two parallel 128K slots and measured prompt
cache reuse. Its private checkpoint was restored into staging on the original
machine and checked for the identity files. A full rebuild and chat recovery on
a second Windows PC still need a test.
