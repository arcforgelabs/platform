# Independent admin recovery inventory

The recovery kit and encrypted state are not a disk backup. Do not mount or
copy the Linux boot disk. The original gateway remains intact during this
setup. Never use a total-loss apply on its state to build a second host.

For each item, record scope, keeper, expiry, approved reissue or recovery,
last consumer, proof and revocation. Keep public IDs in the Deploy. Keep
private material in the approved vault or sealed kit. Do not export root-only
provider files into a shared archive.

| Needed item | Recovery owner and proof |
|---|---|
| Reviewed source and pinned tools | Platform release owner. Fetch exact reviewed main and CI. Verify archive and pinned OpenTofu bytes on WIN11-BARE. |
| Linode and Tailnet access | Samuel and each account owner. Test existing independent Linode console and Tailnet login. Use the existing enrolled hardware and the existing scoped join-key issuer. Reissue only the short-lived named inputs. See the build guide. |
| Hardware SSH and operator rights | Samuel. Verify the existing native key and exact public host pin. Confirm a fresh sign-in and rejected root login. Do not transfer old SSH private keys. |
| State and state credentials | Platform security. Put the passphrase in separately recoverable custody. Read and decrypt both copies. Compare both IDs and require an unchanged plan. Reissue the scoped R2 key at its owner. The kit must not need the old gateway to decrypt this state. |
| GitHub App and source approval | GitHub organization owner and Samuel. Leave the old key on the old host. Prove a fresh key for the same App, its full existing authority, the pinned installation, scoped token mint and revocation. Verify the native exact placement approval and OpenBao sentinel. No reissue or replay under an uncertain placement result. |
| age and OpenBao machine trust | OpenBao/security owner. Generate a new local age key. Test independent decryption of the kit before any reseal. Do not replace the old machine role during setup. Follow the deferred switch gate. |
| Provider and state keys for other stacks | Each stack owner. Inventory plan and apply separately with the [secret register](../../../docs/secrets/register.toml). [Stack-key migration](../../../docs/stack-keys.md) is off by default; confirm each actual key source. Reissue on the approved route. Never assume an OpenBao backup includes local provider credentials. |
| Order, deploy, operator and audit tools | Platform owner. Prove the exact source, private journal, named approval, source locks and read-only reach. For writes use an approved test target and a reviewed one-writer handoff. |
| Backup and restore requests | Backup owner. Prove the dispatcher and existing target-local schedule separately. On an approved test target, prove an off-host read and a bounded restore. |
| Console access and customer runtime | Respective service owners. Verify these separately from admin recovery. Leave the customer hosts and customer sign-in untouched. A working customer app does not prove the admin writer works. |

## Timed drill

1. The coordinator records the exact Deploy, scope, test target, reviewers
   and stop points. Do not add a provider, VPS or warm standby for the drill.
2. Simulate loss by not using the old gateway or its SSH, state key, App key,
   stored credentials, signing helper or journal service.
3. Start the clock before retrieving source and the sealed kit. Record UTC
   start and stop times for access, kit, build, closure, state, admin proofs
   and cleanup. Record blocked time separately, not as zero.
4. Run only already approved effects or read and recovery checks. A one-use
   build consumed earlier is not a second build permit. If recovery needs an
   extra effect, stop and get its own approved drill scope.
5. Verify a fresh hardware login, exact role receipt, ciphertext and unchanged
   state plan. Use the inventory for the remaining proofs. Keep the old writer
   on until a separate handoff, and never start a second writer.
6. Verify revocation after each temporary input's last consumer. Keep the
   encrypted copies and receipts. Report elapsed time and failed, skipped or
   blocked functions. Report no recovery time target as achieved unless every
   required proof passed independently.
