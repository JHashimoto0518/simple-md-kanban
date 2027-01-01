---
title: .tasksの書式をClaudeに教えるskillを作る
status: done
priority: medium
due: 2027-01-01
completed: 2027-01-01 21:39
---

## 概要

Claude が書式を知る手段が README しかなく、ほかのリポジトリで使うと毎回説明が必要になる。`.tasks` の書式と更新のしかたを skill にまとめる。

Claude Code への依頼文:

```plain
README.mdとdocs/design.mdを読んで、.tasksの書式をClaudeに教えるskillを設計して。
```

## 手順

- [x] プラグインとしての配置を決める（hook のタスクと共通）
- [x] skill に書く内容を決める（書式、ファイル名、コメントは末尾に追記すること）
- [x] skill を作る
- [x] このリポジトリの README を参照できない別のリポジトリで、作成と更新を試す

## コメント

### 2027-01-01 19:08 Claude

- 配置: リポジトリのルートをプラグインにする（`.claude-plugin/plugin.json`、`skills/manage-tasks/SKILL.md`）。hook は `hooks/` に置く
- 確認: 別のリポジトリでプラグインを読み込み、作成、コメントの追記、完了が書式どおりにできた
- 未確認: GitHub からの `/plugin install`（`main` に取り込んでから試す）
