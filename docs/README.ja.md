<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center"><b>Claude Code</b> と <b>Codex</b> の使用量上限を Windows の最前面に表示し、その作業状況に反応するピクセルマスコットです。</p>

<p align="center"><a href="../README.md">English</a> · <a href="README.pt.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.de.md">Deutsch</a> · <a href="README.zh.md">简体中文</a> · <b>日本語</b> · <a href="README.ru.md">Русский</a></p>

> 非公式プロジェクトです。Anthropic および OpenAI とは無関係です。

## プレビュー

![PETAI](img/ja/preview.gif)

![Claude と Codex が作業中の PETAI バーモード](img/ja/bar.png)

![2体のマスコットがお互いにジョークを言い合う様子](img/ja/joke.png)

## 表示内容

| | Claude Code | Codex |
|---|---|---|
| 表示される条件 | `claude` にログインしている | `codex` にログインしている |
| 使用量 | 5時間セッションと週間(7日)の上限、リセットまでの時間 | 5時間セッションと週間(7日)の上限、リセットまでの時間 |
| バー | オレンジ | ブルー |
| マスコット | オレンジ色で、Claude の作業状況に反応 | 同じマスコットの黒色で目は青、Codex に反応 |

- **片方だけログイン:** そちらだけを表示します。**どちらもログインなし:** 使用量は表示されず、CLI で `claude` または `codex` を実行するよう案内します。
- **両方ログイン:** 上段に Claude、下段に Codex。マスコットは同じシーンを共有し、あいさつを交わし、相手が作業を終えると一緒に喜び、ジョークを言い合います。1体だけのときは、あなたにジョークを言います(メニューの「ジョークを言う」)。
- 太陽・月・星がリアルタイムで動くシーン、**実際の天気**(雨の日は傘を持って登場)、視覚効果。すべてメニューからオフにできます。
- **いる場所に合わせた背景:** 田舎(納屋、風車)、小さな町(家、教会)、大都市(夜は窓が灯るビル)。それぞれ海あり/なし(砂浜、ヤシ、ヨット)。位置情報から自動判定、またはメニュー > *背景* で選択。
- **上限の100%に到達?** そのマスコットはちょっと休暇に出ます。シーンから消えて「すぐ戻ります」の吊り看板だけが残り、その行には「すぐ戻ります」が固定表示され、リセットまで続きます。
- **バー**モード(画面上部、幅と高さを変更可能)または**カード**モード。
- Python 標準ライブラリのみ(tkinter)。`pip` も Electron も不要です。

## 言語

PETAI は Windows の言語を自動で選び、見つからない場合は英語になります。右クリックメニュー > **言語** から変更できます: English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский。マスコットのジョークは言語ごとに用意されています。

## インストール

**`Instalar.cmd`**(または `setup.pyw`)をダブルクリックします。ウィザードでフォルダ、ショートカット、Windows 起動時の自動開始、見た目を選ぶと、現在のユーザー向けにインストールされます。管理者権限は不要です(`%LOCALAPPDATA%\Programs\ClaudePet`)。アンインストール: 設定 > アプリ、または `setup.pyw --uninstall`。

サイレントインストール:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Windows 10/11 と、tkinter を含む Python 3 が必要です。Python がない場合、`Instalar.cmd` が `winget` で 3.12 をインストールするか確認します。

## 使い方

インストールせずに使うには: **`Abrir.cmd`**(または `pythonw claudepet.pyw`。`pythonw claudebar.py` はマスコットなしでバーのみ起動します)。

- ドラッグで移動。**右端**をドラッグで幅、**下端**をドラッグで高さを変更(シーンとマスコットも拡縮します)。使用量をクリックするとパネルが開きます。
- 右クリック: メニュー(バー/カード、補正、ジョーク、Codex の表示、言語、アップデート、常に最前面)。
- `–` でトレイに最小化。同時に起動できるのは1つだけです。
- 設定は `%APPDATA%\ClaudeBar\` に保存されます。

## 数値の取得元

- **Claude:** Claude Code のログイン情報(`~\.claude\.credentials.json`)で `GET api.anthropic.com/api/oauth/usage` を呼び出します。ドキュメント化されていないエンドポイントのため、変更される可能性があります。5分ごとに取得し、失敗時は最後の実測値を保持します。API が使えない場合は `~\.claude\projects` からのローカル推定値(`~` 付き)に切り替わります。トークンが期限切れの場合は、`claude` で `/login` を実行してください。
- **Codex:** `~\.codex\sessions` にあるセッションファイルの `rate_limits` フィールドをローカルのみで読み取ります。ネットワークは使いません。Codex がそのウィンドウでの初回使用を記録すると、上限が表示されます。
- マスコットはトランスクリプトを読んで状態を推測します。**フックはインストールされず**、Claude Code や Codex の設定も変更されません。

## セキュリティとプライバシー

- Claude のトークンはローカルファイルから読み取られ、`api.anthropic.com`(HTTPS)**のみ**に送信されます。保存もログ出力もされません。Codex のログインは存在確認のみで、どこにも送信されません。
- **天気(任意、デフォルトでオン):** `ipwho.is`(あなたのグローバル IP)と `api.open-meteo.com`(緯度経度を約11 kmに丸めたもの)に問い合わせます。IP の照会を避けるには「天気の場所を設定...」を使い、オフにするには「実際の天気を表示(おおよその位置情報を使用)」のチェックを外します。
- **背景(天気と同じスイッチ):** ときどき、同じく丸めた緯度経度(約11 km)で `nominatim.openstreetmap.org`(場所の種類・人口)と `marine-api.open-meteo.com`(近くに海があるか)に問い合わせます。メニューで手動設定すれば何も問い合わせません。
- 天気以外: テレメトリーなし、実行時のダウンロードなし。アプリは `~\.claude` と `~\.codex` を読み取るだけで、書き込み先は `%APPDATA%\ClaudeBar` のみです。
- Python コードとして配布しており `.exe` ではないため、ウイルス対策ソフトにブロックされません。

## 自動アップデート

起動の20秒後と、その後6時間ごとにリポジトリを確認します。新しいバージョンがあれば、ダウンロード、検証を行い、同じ場所で再起動します。メニュー: オン/オフ、「今すぐ更新を確認」、「直前の更新を元に戻す」。

セキュリティ([`updater.py`](../updater.py)): `Math-benites/petai` と GitHub のホストのみ許可。すべてのファイルが `MANIFEST.sha256` と一致する必要があります。インストールするのは `.py`、`.pyw`、`.svg`、`.md`、`.txt`、`LICENSE`、`VERSION` のみ。先に構文チェックを行い、失敗した場合は何も変更されません。`.git` があるフォルダは更新されません。真正性は GitHub の HTTPS とリポジトリ所有者のアカウントに依拠します。それで不十分な場合は、自動アップデートをオフにしてください。

**バージョンの公開(メンテナー向け):** `VERSION` を編集し、`python tools/make_manifest.py` を実行して、commit と push をします。新しい言語を追加するには、`locales/<code>.py`(`locales/en.py` をコピー)を追加し、`i18n.py` に登録して、`python tools/check_locale.py <code>` を実行します。

## ライセンス

- **コード**(`claudebar.py`、`claudepet.pyw`、`tray.py`、`updater.py`、`i18n.py`、`locales/`): MIT。[`LICENSE`](../LICENSE) を参照。シーンとアニメーションは [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet)(MIT、© 2026 Harriszed)を改変したものです。
- **マスコットのアート**(`pet-assets/*.svg`): MIT では**ありません**。キャラクターの権利は Anthropic に帰属し、再配布のライセンスはありません。個人利用のみです。詳細は [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md) を参照。フォークする場合は、アートを差し替えるか許可を得てください。
