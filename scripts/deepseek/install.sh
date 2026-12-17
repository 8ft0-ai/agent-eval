#!/bin/bash
set -euo pipefail
bash "$(dirname "${BASH_SOURCE[0]}")/../phase2/install-system-deps.sh"
if ! bwrap --unshare-net --ro-bind / / -- /bin/true; then
  sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
  bwrap --unshare-net --ro-bind / / -- /bin/true
fi
cli="$RUNNER_TEMP/cli"
mkdir -p "$cli/bin"
cp scripts/deepseek/npm/package*.json "$cli/"
cd "$cli"
printf '%s  package-lock.json\n' e698ccc70d017fca3d65f81e18cb6bcad74b51ba89117b3eb1e7b858aa8d5035 | sha256sum -c -
npm ci --engine-strict --no-audit --no-fund
printf '%s  package-lock.json\n' e698ccc70d017fca3d65f81e18cb6bcad74b51ba89117b3eb1e7b858aa8d5035 | sha256sum -c -
install "$(command -v node)" bin/node
ln -s ../node_modules/.bin/dsh bin/dsh
node -e 'if(require("./node_modules/@deepseek-ai/dsh/package.json").version!=="0.2.2-rc.5")process.exit(1)'
