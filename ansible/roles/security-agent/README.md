# security-agent

The Wazuh agent and Grafana Alloy on one Arc Forge server (platform#185). Overview and order: [`../wazuh-manager/README.md`](../wazuh-manager/README.md).

- Pinned packages (`defaults/main.yml`), apt keys checked by fingerprint, packages held.
- Agent: active response off, remote upgrade off (Ansible upgrades it from the pinned apt source), no remote commands (`files/local_internal_options.conf`), no enrolment. Its key is made on `wazuh-1` and placed by this role (`no_log`). The agent starts only when the key exists.
- File integrity (realtime, no file content sent; secret paths attributes only), system logs, the listening ports command, SCA and inventory (`templates/ossec.conf.j2`). Per role: `files/ossec-roles/<role>.xml`. Role `gateway` (prod-forge-gateway only) also watches `/usr/local/sbin`, `/usr/local/libexec/platform-runner`, `/opt/platform-tools` and `/etc/arcforge/platform` (rules 100312 high, 100314 critical). Expect high emails from normal work: a gateway role run on a new commit rewrites `box-users-sync.ref` and each changed script, and turning the order runner on or off changes `order-runner.enabled`. These files are watched on purpose, not ignored.
- Alloy: host metrics and the system journal (`files/alloy/base.alloy`), plus `wazuh-manager`, `openbao` or `keycloak`. Push only; its UI listens on 127.0.0.1. Its token comes from `tofu/grafana` and Alloy starts only when the token exists.
- Customer hosts: the role stops unless the inventory sets `security_agent_customer_approved` (Samuel's step 10 yes).

Inventory variables: `security_agent_provider`, `security_agent_roles`, `security_agent_wazuh`. Keycloak boxes: `security_agent_keycloak_management`, `security_agent_keycloak_management_scheme`, `security_agent_keycloak_cert_url`, and `security_agent_backup_glob` where the backup job writes no age metric (none now: both Keycloak boxes write it after each upload; an empty glob removes an older age timer).
