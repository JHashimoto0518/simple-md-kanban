#!/usr/bin/env bash
set -euo pipefail

sudo mkdir -p "$HOME/.claude"
sudo chown -R "$(id -u):$(id -g)" "$HOME/.claude"

sudo apt-get update
sudo apt-get install -y python3
