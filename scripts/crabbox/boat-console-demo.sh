#!/usr/bin/env bash
set -eo pipefail

# Boat provides NVM with Node 22. Match the Console CI Node major.
. "$HOME/.nvm/nvm.sh"
nvm use 22

cd ui
export CI=1
package_manager=$(node -p 'require("./package.json").packageManager')
time npm exec --yes --package="$package_manager" -c '
  pnpm install --frozen-lockfile &&
  pnpm exec playwright install --with-deps chromium &&
  pnpm test:demo-state
'
time npm exec --yes --package="$package_manager" -c 'pnpm test:demo-state'
