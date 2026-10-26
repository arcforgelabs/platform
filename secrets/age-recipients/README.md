# age recipients

This folder holds **public** age keys (recipients) only. A recipient can encrypt. It cannot decrypt. These files are safe in git.

| File | Key | Made by |
|---|---|---|
| `yubikey-keychain.txt` | YubiKey "keychain", PIV slot 1 | `scripts/yubikey-setup.sh key keychain` |
| `yubikey-safe.txt` | YubiKey "safe", PIV slot 1 | `scripts/yubikey-setup.sh key safe` |
| `yubikey-offsite.txt` | YubiKey "offsite", PIV slot 1 | `scripts/yubikey-setup.sh key offsite` |
| `paper.txt` | The paper age key, OpenBao recovery kit only | Later: once the offsite place for the printed copy is planned |

## File format

- Lines that start with `#` are comments: the key name, serial number, slot, PIN and touch policy, and the date.
- Exactly one line is the recipient. A YubiKey recipient starts with `age1yubikey1`. The paper recipient starts with `age1` and is not a YubiKey recipient.
- Check the YubiKey files with `scripts/yubikey-setup.sh status`.

## Where the private parts are

- **YubiKey:** the private key is made on the key and cannot leave it. Each decryption needs the PIV PIN (once per session) and a touch. `age-plugin-yubikey` also uses an *identity stub*: a text line with the serial number, the slot and a key tag. The stub is not secret and holds no private key. The setup script does not keep it. The plugin does not need it on disk. SOPS and `age -d` need it in an identity file. To make one when you need to decrypt, run `age-plugin-yubikey --identity --serial <serial> --slot 1 >> ~/.config/sops/age/keys.txt`.
- **Paper key (self-hosted only):** Samuel's rule (26 Oct 2026, platform#193): paper recovery codes are allowed only for self-hosted systems, and cloud apps get none. So the paper key may open the OpenBao recovery kit (`secrets/recovery/`) and nothing else. It is made on the live USB, printed, and never touches a disk. It is made only once the offsite place for the printed copy is planned. Until then the kit goes to the three YubiKeys alone.

## Who reads this folder

- **SOPS:** `.sops.yaml` lists every recipient in this folder under `age:` for the bootstrap secrets in `secrets/`. Any one of the three YubiKeys can then decrypt. The paper key, once made, is listed on the `secrets/recovery/` rule only. SOPS 3.10 or later is necessary for `age1yubikey1` recipients. When a recipient is added or replaced, update `.sops.yaml` and run `sops updatekeys` on each file in the same pull request.
- **OpenBao init script (platform#25):** it reads the recipient line from every `*.txt` file here and encrypts the init output (recovery keys and the first root token) to all of them at once. It must stop if any YubiKey file is missing or is not a YubiKey recipient. It adds `paper.txt` when that file exists. The output goes to the recovery kit and is never shown on the screen.

## Replacing a key

If a key is lost, remove its file in a pull request. Re-encrypt every SOPS file and the recovery kit to the remaining recipients. Then set up the replacement key with the setup script.
