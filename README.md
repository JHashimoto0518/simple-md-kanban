# Simple MD Kanban

リポジトリ内の `.kanban/tasks/*.md` を、人はブラウザのカンバンから、Claude はファイルの直接編集で管理するツール。

## 使い方

Python 3.10 以上が必要。追加のインストールは不要。

```bash
cd タスクを管理したいリポジトリ
python3 /path/to/simple-md-kanban/app/server.py
```

表示された URL をブラウザで開く。`.kanban` は、最初のタスクを作成したときに作られる。

- 画面のヘッダーには、アプリ名の横に `.kanban` があるフォルダーの名前（通常はリポジトリ名）が表示される。
- タスクと設定の置き場所（`.kanban`）を変える: `--dir`
- ポートを変える: `--port`（既定は 8787。使用中なら次の番号を試す）

### Claude Code と使う

プラグインとして導入すると、Claude がタスクの書式と更新のしかたを理解する。Claude Code で次を実行する。

```text
/plugin install JHashimoto0518/simple-md-kanban
```

導入後は「〇〇というタスクを追加して」と頼んだり、タスクの ID を送って着手を頼んだりできる。

## タスクの書式

ファイル名は `日時-補足.md`。拡張子を除いた部分が ID になる。

補足の付け方は、`.kanban/config.json` の `filename` で選ぶ。

```json
{ "filename": "title" }
```

| 値 | 補足 | 例 |
|---|---|---|
| `slug`（既定） | 英数字だけの短い名前 | `20270102-0830-branch-strategy.md` |
| `title` | タイトル。文字と数字以外は `-` に置き換え、210バイト（日本語で70文字）までにする | `20270102-0830-ブランチ戦略をルール化する.md` |

設定は途中で変更でき、次に作るタスクから適用される。既存のファイルは改名されない。

`slug` の場合、画面から作成したときの補足は次のように付く。

- タイトルが英数字と記号だけなら、タイトルから作る。
- 日本語などを含むなら、このリポジトリで Claude Code が起動しているときだけ、Claude が英語で付ける。作成に数秒かかり、Claude の利用量を少し消費する。
- Claude Code が起動していないときや、失敗したときは、タイトルの英数字だけを使う。英数字がなければ日時だけになる。

```markdown
---
title: ALBのリスナールールを整理する
status: doing
priority: high
due: 2027-01-15
---

## 概要

不要なルールを洗い出して削除する。

## 手順

- [x] 現状のルールを取得する
- [ ] 未使用のルールを特定する

## コメント

### 2026-12-30 15:31 佐藤

優先度10のルールは残すこと。
```

| 項目 | 値 | 省略 |
|---|---|---|
| `title` | 1行の文字列 | 不可 |
| `status` | `todo` / `doing` / `waiting` / `done` | 不可 |
| `priority` | `high` / `medium` / `low` | 可（`medium` とみなす） |
| `due` | `YYYY-MM-DD` | 可 |
| `completed` | `YYYY-MM-DD HH:MM`（完了日時） | 可 |

- フロントマターは「キー: 値」の1行1項目で書く。上記以外の項目は、画面から更新しても残る。
- 値に `: ` や ` #` を含むときは `"` で囲む。
- 画面から `status` を `done` にすると `completed` に現在の日時が入り、`done` から戻すと消える。ファイルを直接編集するときは、`completed` も合わせて書き換える。
- 見出しの前後には空行を1つ入れる。
- コメントは末尾に追記する。
- 書式が正しくないファイルは、画面の「要修正」列に理由とともに表示される。

## 構成

```text
app/
  server.py           HTTP と JSON の変換
  store.py            データソースとの境界（4操作の約束、項目の検査）
  markdown_store.py   Markdown 用の実装
  claude_slug.py      Claude によるファイル名の補足の生成
  static/             ブラウザに配信するファイル
    index.html        画面の構造
    style.css         画面の見た目
    app.js            画面の動作
    vendor/           marked（Markdown の表示）、DOMPurify（表示内容の無害化）
  tests/              テスト
.claude-plugin/       Claude Code のプラグインの定義
skills/manage-tasks/  タスクの書式と更新のしかたを Claude に教える skill
```

データソースを替えるときは、`store.py` に書いた4操作を持つクラスを追加し、`server.py` の `main()` で生成しているストアを置き換える。Claude 向けの指示も、新しいデータソースに合わせて書き換える。

## 制限

- 自分のPCで使う前提で、`127.0.0.1` だけで待ち受ける。認証はない。
- 画面にコメント専用の入力欄はない。コメントは「本文を編集」で書き足す。
- 更新の競合はファイルの内容で検知する。照合から書き込みまでの一瞬に、ほかのプログラムが同じファイルを書き換えた場合は検知できない。

## テスト

```bash
python3 -m unittest discover app
```

## ライセンス

本体は [MIT License](LICENSE)。`app/static/vendor/` に同梱している次のライブラリは、それぞれのライセンスに従う。

| ライブラリ | ライセンス |
|---|---|
| marked 18.4.5 | [MIT License ほか](app/static/vendor/marked-LICENSE) |
| DOMPurify 3.5.2 | [Apache License 2.0](app/static/vendor/purify-LICENSE)（MPL-2.0 との選択制） |

どちらも npm の配布版を変更せずに同梱している。
