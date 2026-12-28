<div align="center">

[English](README.md) | **日本語**

<img src="assets/logo.svg" alt="reach" width="338">

**[Herdr](https://herdr.dev) で、いまのペインを離れずに別のエージェントへ返信。**

![Herdr 0.9.5+](https://img.shields.io/badge/Herdr-0.9.5%2B-bb9af7)
![macOS and Linux](https://img.shields.io/badge/macOS%20%7C%20Linux-7aa2f7)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-9ece6a)
[![MIT](https://img.shields.io/badge/license-MIT-e0af68)](LICENSE)

<img src="assets/demo/demo.gif" alt="Ctrl+B → コンマでエージェント一覧を開き、j と k で選んで Tab で返信。Ctrl+B → ピリオドで URL とファイルを選択" width="860">

<sub>実際の Herdr と Reach を使用。エージェント・会話・ファイルを開く操作にはテスト用のデータとコマンドを使っています。</sub>

</div>

たとえば、`storefront` のテスト結果を見ているときに、`orders` から「タイムアウトのテストも追加しますか？」と聞かれたら、`Ctrl+B` → `,` で一覧を開きます。`j` / `k` で質問を選び、`Tab` で返信を書いて `Enter` で送信。画面には `storefront` のテスト結果が残ります。

| 動画のキー | できること |
|---|---|
| `Ctrl+B` → `,` | 質問待ちを確認し、`Enter` で移動、`Tab` で返信 |
| `Ctrl+B` → `.` | ペインに表示された URL やファイルを選んで開く |
| `Ctrl+B` → `0` | [新しいエージェントに依頼する](#新しいエージェントに任せる)。Git worktree を作成可能 |
| `Ctrl+B` → `m` | [Claude Code のセッションを選んでまとめて compact する](#まとめて-compact-する) |

この 4 キーは下の設定例で割り当てます。Herdr のプレフィックスを変えている場合は `Ctrl+B` を読み替えてください。

## 導入

Herdr 0.9.5 以降と Python 3.9 以降が必要です。macOS と Linux で動きます。

```sh
git clone https://github.com/sodeyama/herdr-reach
herdr plugin link herdr-reach
```

Herdr の `config.toml` に次の設定を追加し、`herdr server reload-config` を実行します。`Ctrl+B` → `,` で一覧が開けば準備完了です。

```toml
[[keys.command]]
key = "prefix+,"
type = "plugin_action"
command = "sodeyama.reach.say"
description = "what every session is doing"

[[keys.command]]
key = "prefix+0"
type = "plugin_action"
command = "sodeyama.reach.delegate"
description = "hand a request to a new agent"

[[keys.command]]
key = "prefix+m"
type = "plugin_action"
command = "sodeyama.reach.compact"
description = "compact the full sessions"

[[keys.command]]
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
description = "open a link or file"
```

## 使い方

一覧では `j` / `k` または上下の矢印で選択を動かし、`Esc` で閉じます。矢印は日本語入力がオンのままでも使えます。

入力欄では `ctrl+j` で改行します。貼り付けただけで送信されることはありません。

### エージェントの一覧と返信

一覧の上部には、いまのセッションの依頼や直近の返答が表示されます。ほかのエージェントは、承認や質問のダイアログを開いているものが先頭に来ます。続いて、返答の末尾に質問があるものが待ち時間の長い順に並びます。

- `j` / `k` で選び、`Enter` または角括弧のキーでそのペインへ移動します。
- `Tab` で最後の返答を読みながら返信できます。ダイアログが開いている場合は `Tab` でもそのペインに移動します。

**会話ログの扱い**

Reach は、Herdr がセッション ID を取得できた Claude Code と Codex のログ末尾をローカルで読みます。一覧の作成に外部 API や AI モデルは使いません。会話の一部が画面に出るため、画面共有時はご注意ください。疑問符のない依頼は質問として検出できません。

### リンクとファイル

`Ctrl+B` → `.` で画面下から順に URL と実在するファイルを一覧にします。動画では `j` で URL、`k` で `report.md` に戻り、`Enter` でファイルを開くコマンドに渡します。相対パスはペインの作業フォルダを基準にします。行末で折り返した可能性のある URL には、行をつないだ候補（`joined lines`）も表示します。

拡張子別の設定がなければ、拡張子のない実行ファイルや `.command`、`.app` などはフォルダ内の場所を表示します。

### homerow と組み合わせる

[標準の homerow](https://github.com/sodeyama/herdr-homerow/blob/main/README.ja.md) を併用すると、一覧にはサイドバーと同じキーが付きます。`j` と `k` は一覧の移動用です。homerow が `m` を使っている場合は Reach に空いているキーを割り当てるか、homerow の `agents` から `m` を外して setup を再実行してください。

SSH 接続先の操作には [homerow の複数マシン用クライアントと接続先用プラグイン](https://github.com/sodeyama/herdr-homerow/blob/main/client/README.md#リモートで使えるショートカット) を使います。接続先で `Ctrl+B` → `.` を押すと、URL は手元で開き、ファイルは接続先で読み取り専用表示します。URL 一覧から `Tab` でファイル一覧に移れます。

### 新しいエージェントに任せる

<img src="assets/demo/tasks.gif" alt="Ctrl+B → 0 で Codex と依頼内容を選びブランチ名を確認。Ctrl+B → m で使用率を確認し、Space で対象を変更" width="860">

動画ではブランチ名と compact の対象を確認し、どちらも実行前に `Esc` で閉じています。

1. `Ctrl+B` → `0` でエージェントを選びます。一覧内で `0` を押すと Herdr で開いている別のリポジトリを選べます。
2. 依頼を書いて `Enter` を押します。Git リポジトリの外では、そのフォルダで作業を開始します。
3. Git リポジトリでは候補のブランチ名を確認し、`Enter` で開始します。名前を空にすると同じ作業フォルダを使います。日本語だけの依頼には日時を使った名前を提案します。

worktree を作るときは `origin` の取得を試み、既定ブランチ、`origin/main`、`origin/master` の順で開始点を探します。見つからなければ現在のコミットを使います。

依頼文はプラグインの状態保存先の `requests` に平文で保存し、起動するコマンドの最後の引数として渡します。秘密情報を含めないでください。保存から 7 日を過ぎたファイルは、次に依頼を開始するときに削除します。

### まとめて compact する

`Ctrl+B` → `m` で Claude Code のセッションを使用率順に表示します。既定では 60% 以上が選択済みです。`Space` または角括弧のキーで対象を変更し、`Enter` で選択したセッションへ `/compact` を送信します。未送信の入力や開いたダイアログがある場合、または入力欄を検出できない場合は対象外です。

ステータスラインの `ctx:84%` など、`ctx` または `context` に続く使用率を読みます。読み取れない場合は取得できればトークン数を表示し、自動選択しません。

## 設定

`herdr plugin config-dir sodeyama.reach` で表示されるフォルダに `config.toml` を作ります。設定ファイルを使うには Python 3.11 以降が必要です。変更は、次に画面を開いたときから効きます。

### 任せる先

設定がなければ、`claude`・`codex`・`gemini`・`opencode` のうち、入っているものが並びます。アカウントやモデル、オプションを使い分けるときは、自分で並べます。

```toml
[delegate]
# worktree の場所。書かなければ Herdr が決めます。
path = "~/src/{repo}-{branch}"

[[delegate.agents]]
name = "Claude Code"
command = "claude"

[[delegate.agents]]
name = "Codex"
command = "codex"
```

上から順に `1`、`2`、`3` のキーが付きます。コマンドは新しいシェルに打ち込まれ、最後の引数として依頼文が付きます。そのため、エイリアスやシェル関数も使えます。

### まとめて compact するときの設定

既定値は次のとおりです。

```toml
[compact]
threshold = 60        # この使用率から、最初に印を付ける
command = "/compact"  # 要約で重視してほしいことを後ろに書き足せます
before = ""           # 先に送るコマンド
saved = ""            # そのコマンドが書くファイル
```

`before` には、作業の状態を書き残す自作のコマンドを指定します。compact で失われやすい情報を残すためのものです。Reach は送信後に 1 秒待ち、入力欄が空であることを確認してから compact を送ります。先のコマンドの完了は確認しません。`saved` も書いておくと、作業の終わりにそのファイルが書かれているセッションでは `before` を省きます。`{session}` はセッション ID に置き換わります。

```toml
[compact]
before = "/handoff"
saved = "~/.claude/handoff/{session}.md"
```

### リンクとファイルの開き方

既定では、macOS は `open`、Linux は `xdg-open` で開きます。

```toml
[open]
url = ["open", "-a", "Firefox"]
file = ["code"]
".md" = ["open", "-a", "Marked 2"]
```

リンクやパスは最後の引数として付きます。拡張子ごとの指定は `file` より優先されます。

## 開発

```sh
tests/run.sh   # 単体テストのあと、使い捨ての環境で本物の Herdr を動かします
```

テストは、手元の Herdr の設定・セッション・会話の記録に触れません。別の Herdr で試すときは `HERDR_BIN` で指定します。

動画の再収録は [デモの作り方](assets/demo/README.md) を参照してください。

## ライセンス

[MIT](LICENSE)。reach は有志が作ったプラグインで、Herdr の公式のものではありません。
