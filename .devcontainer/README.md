# devcontainer.json について

| 項目 | 役割 |
|---|---|
| `remoteUser` | コンテナ内で使うユーザーを `vscode` に固定する。ベースイメージの既定値と一致するが、`postCreateCommand` の `chown` 先が既定値の変更に暗黙に依存しないよう明示している |
| `mounts`(`/etc/localtime`) | ホストのタイムゾーンに追従させるための読み取り専用マウント |
| `mounts`(`/home/vscode/.claude`) | Claude Code の認証情報・設定・プラグインキャッシュ(`~/.claude`)を named volume で永続化し、コンテナを作り直しても消えないようにする。ボリューム名に `${devcontainerId}` を含めて、リポジトリ(プロジェクト)ごとに状態を分離している |
| `portsAttributes`(`8787`) | コンテナ内の 8787 番を、VS Code が自動で転送しないようにする。8787 番は、コンテナの外で動かす安定版の Simple MD Kanban が使う。コンテナ内で開発版を誤って 8787 番で起動しても、ブラウザから安定版への接続が横取りされないようにするための設定。止められるのは自動転送だけで、以前の転送の復元などは止められない（[トラブルシュート](../docs/troubleshooting.md)）。ポートの使い分けは [README](../README.md#開発版の動作確認) を参照 |
| `postCreateCommand` | - 上記 volume が初回マウント時に `root` 所有になる場合に備え、`~/.claude` を `vscode` 所有に揃える <br />- 前提条件のソフトウェアをインストールする |
| `postStartCommand` | `claude` 本体を導入する。コンテナ作成直後の初回起動でも以降の毎起動でも走るため、初回導入と毎回の最新化を 1 コマンドで兼ねる。 |

詳細は Claude Code 公式ドキュメント「[開発コンテナ](https://code.claude.com/docs/ja/devcontainer#persist-authentication-and-settings-across-rebuilds)」を参照してください。