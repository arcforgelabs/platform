# The restore drill switch (drill.tf). A merged pull request sets it true,
# `sudo platform-tofu apply tofu/staff-keycloak-host` builds the drill, and a
# second pull request sets it false the same hour. Operators have no root
# shell, so `-var` on `platform-tofu tofu` is not a path (#603).
restore_drill = false
