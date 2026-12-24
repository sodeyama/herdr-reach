# reach

[English](README.md) | **日本語**

いまのペインから、[Herdr](https://herdr.dev) のほかの場所へ手を伸ばすプラグインです。

- **すべてのエージェントの状況を見る。** 一番上が自分のセッション、次が質問をして待っているものです。そこへ移動することも、いまの場所から答えることもできます。
- **新しいエージェントに任せる。** 任せる先を選んで依頼を書くと、専用の Git worktree で作業が始まります。
- **画面に出ているリンクやファイルを開く。** 1 つずつにキーが付くので、マウスは要りません。

[homerow](https://github.com/sodeyama/herdr-homerow) と一緒に使うと、エージェントのキーが homerow の表示と同じになります。違うのは、選択の移動に使う `j` と `k` だけです。

## 導入

Herdr 0.9.5 以降と Python 3.9 以降が必要です。macOS と Linux で動きます。

```sh
git clone https://github.com/sodeyama/herdr-reach
herdr plugin link herdr-reach
```

次に、Herdr の `config.toml` に 3 つのキーを足して、`herdr server reload-config` を実行します。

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
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
description = "open a link or file"
```

## 使い方

どの一覧でも、角括弧の中のキーを押すか、`j`・`k` か矢印で動かして Enter で選びます。矢印は日本語入力がオンのままでも使えます。Esc で閉じます。

入力欄では `ctrl+j` で改行します。貼り付けただけで送信されることはありません。

### エージェントの一覧

```text
This session · shop · 検索を速くする · working
Asked:  検索に 3 秒かかる。原因を調べて
Latest: 索引がありません。足すとどれだけ速くなるかを測っています。
─────────────────────────────────────────────────────────────────────────────
Agents · 1 waiting for you
enter go there · tab answer from here · esc close
 [4] api · 署名キーの入れ替え                                      waiting 2d
     #48 をいまマージしてよいですか？ それともリリースまで待ちますか？
 [1] web · ログイン画面の修正                                         working
     5 件のうち 2 件のテストがまだ失敗します。転送の処理を調べます。
 [2] docs                                                                idle
     導入手順を書き直しています。次は Linux の部分です。
```

一番上は、いま自分がいるセッションの状況です。最後に頼んだこと、作業の要約、いまの段階の 3 つが出ます。

Herdr では、作業が終わったエージェントも、最後に質問をして待っているエージェントも、同じ `idle` と表示されます。reach はこの 2 つを見分け、質問があるものを待ち時間の長い順に上へ出します。

一覧の下には、選んでいるエージェントについて同じ 3 つが出ます。エージェントを選ぶと、そのペインへ移動します。いまのペインを離れずに答えたいときは、選択を合わせて Tab を押します。最後の返事の終わりの部分を読みながら返事を書けます。

承認や質問のダイアログを開いているエージェントにも印が付きます。Herdr はダイアログに文字を送らないので、Tab を押したときもそのペインへ移動します。

**情報の出どころ。** Claude Code と Codex が手元のマシンに残す会話の記録の、終わりの部分を読んでいます。外には何も送らず、AI も呼びません。要約は Claude Code が自分で書いたものです。質問は「最後の段落にある、疑問符で終わる文」で判定するので、疑問符のない頼みごとは拾えません。ほかのエージェントは、要約なしで並びます。

### 新しいエージェントに任せる

1. 任せる先を選びます。`0` を押すと、Herdr で開いている別のリポジトリに切り替えられます。
2. 依頼を書きます。
3. ブランチ名を確かめて Enter を押します。名前を空にすると、worktree を作らずにそのフォルダで作業します。

worktree は、`origin` の既定ブランチの最新のコミットから作ります。画面はいまのペインのままで、作業が始まると通知が出ます。フォルダを信頼してよいかなど、始める前の確認で止まったときも通知します。うまくいかなかったときは、依頼文の保存場所を通知に出します。依頼文は 1 週間残ります。

依頼が日本語だけのときは、ブランチ名の候補が `task-0110-0930` のような日時になります。`Issue #48` のような英数字があれば、そこから作ります。

### リンクとファイル

ペインにいま見えているものを、下から順に並べます。ファイルは実在するものだけが出ます。相対パスは、ペインのいまのフォルダから探します。次の行に続いていそうなリンクは、つなげたもの（`joined lines` の印付き）と、その行だけのものの 2 つが出ます。

プログラムや `.command`・`.app` のように、開くと実行されるファイルは、開かずに入っているフォルダを表示します。

## 設定

`herdr plugin config-dir sodeyama.reach` で表示されるフォルダに `config.toml` を作ります。設定ファイルを使うには Python 3.11 以降が必要です。変更は、次に画面を開いたときから効きます。

### 任せる先

設定がなければ、`claude`・`codex`・`gemini`・`opencode` のうち、入っているものが並びます。アカウントやモデル、オプションを使い分けるときは、自分で並べます。

```toml
[delegate]
# worktree の場所。書かなければ Herdr が決めます。
path = "~/src/{repo}-{branch}"

[[delegate.agents]]
name = "claude（仕事用）"
command = "CLAUDE_CONFIG_DIR=~/.claude-work claude"

[[delegate.agents]]
name = "codex（速い方）"
command = "codex --model gpt-6.2-sol"
```

上から順に `1`、`2`、`3` のキーが付きます。コマンドは新しいシェルに打ち込まれ、最後の引数として依頼文が付きます。そのため、エイリアスやシェル関数も使えます。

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

## ライセンス

[MIT](LICENSE)。reach は有志が作ったプラグインで、Herdr の公式のものではありません。
