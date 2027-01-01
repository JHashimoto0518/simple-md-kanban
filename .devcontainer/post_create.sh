#!/usr/bin/env bash
# コンテナ作成時に 1 回だけ実行する。
set -euo pipefail

# ~/.claude の volume は初回マウント時に root 所有になることがあるため、vscode 所有にそろえる
sudo mkdir -p "$HOME/.claude"
sudo chown -R "$(id -u):$(id -g)" "$HOME/.claude"

sudo apt-get update
sudo apt-get install -y python3
