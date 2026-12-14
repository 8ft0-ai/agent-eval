#!/usr/bin/env bash
set -euo pipefail

# Phase 2 uses Ubuntu's signed distribution repositories only. Unrelated
# preinstalled third-party repositories must not block the frozen harness.
args=()
if [[ "${PHASE2_LOCKED_INSTALL:-0}" == 1 ]]; then
    sources=/etc/apt/sources.list.d/ubuntu.sources
    test -r "$sources"
    args=(-o "Dir::Etc::sourcelist=$sources" -o Dir::Etc::sourceparts=- -o APT::Update::Error-Mode=any)
fi
sudo apt-get "${args[@]}" update
sudo apt-get "${args[@]}" install -y bubblewrap socat
