# Discord Message Summarizer

Discordの指定チャンネルのメッセージを自動収集し、Gemini AIで要約・分類して、Notionの各トピックページに投稿します。

## 特徴

- **Discordメッセージ取得**: 指定チャンネルの新着メッセージ（または全メッセージ）を一括取得
- **Gemini AIによる要約**: `gemini-2.5-flash` でメッセージを自然言語で要約
- **トピック分類**: 要約をNotionの子ページ名（トピック）に基づいてサブ要約に分解・ラベル付け
- **Notionへ自動投稿**: 各サブ要約を対応するNotionトピックページへ追記
- **ヒューマンインザループ**: 要約生成前・Notion投稿前にユーザー確認を挟む
- **前回チェック時刻の管理**: チャンネルごとの最終取得時刻を記録し重複取得を防止

## システムアーキテクチャ

```mermaid
flowchart TD
    A["①  Discordチャンネルからメッセージを取得<br>────────────────────────────────<br>例）太郎: 「受付で英語対応したことある？」<br>    花子: 「ブースのセキュリティ対応ってどうですか？」<br>    次郎: 「英語で話したことはないですね。」<br>    裕子:「セキュリティは自己責任です。」"]

    B["②  Geminiで全体を要約<br>────────────────────────────────<br>例）受付での英語対応の必要性について話し合い、過去には英語で話したことがないとのこと。また、ブースのセキュリティは基本的に自己責任であると話し合う。"]

    C["③  Geminiで話題ごとに分解する。(サブ要約)<br>────────────────────────────────<br> サブ要約1: 受付での英語対応の必要性について話し合い、過去には英語で話したことがないとのこと。<br>──────────────────<br> サブ要約2: ブースのセキュリティは基本的に自己責任であると話し合う。"]

    D1["④  Notionトピックページへ追記<br>────────────────<br>📄 受付・言語対応"]
    D2["④ Notionトピックページへ追記<br>────────────────<br>📄 ブース設営"]
    D3["📄 電源 / ネットワーク ..."]

    A -->|Gemini API| B
    B -->|Gemini API| C
    C -->|英語対応サブ要約| D1
    C -->|セキュリティサブ要約| D2
    C -->|該当なし → スキップ| D3

    style A fill:#5865F2,color:#fff
    style B fill:#4285f4,color:#fff
    style C fill:#4285f4,color:#fff
    style D1 fill:#000,color:#fff
    style D2 fill:#000,color:#fff
    style D3 fill:#555,color:#fff
```

### データフロー

```mermaid
sequenceDiagram
    participant User as ユーザー
    participant Main as main.py
    participant DM as DiscordManager
    participant LLM as LLMManager
    participant NM as NotionManager

    User->>Main: python main.py
    Main->>NM: get_child_page_map()
    NM-->>Main: topic_page_map {トピック名: page_id}

    Main->>DM: run(mode="classify")
    DM-->>User: チャンネル一覧を表示
    User->>DM: チャンネル選択

    DM->>DM: get_messages(channel_id)
    DM-->>User: メッセージ件数を表示

    User->>DM: 要約生成確認 (y/n)
    DM->>LLM: call(要約プロンプト)
    LLM-->>DM: summary テキスト
    DM-->>User: 要約を表示

    DM->>LLM: call_json(分解プロンプト)
    LLM-->>DM: sub_summaries [{label, summary}, ...]
    DM-->>User: サブ要約一覧を表示

    User->>DM: Notion投稿確認 (y/n)
    loop 各サブ要約
        DM->>NM: append_summary_to_page(page_id, content)
        NM-->>DM: 追記完了
    end
    DM->>DM: save_last_check_times()
```

## ファイル構成

```
DicordSummay/
├── main.py                      # エントリーポイント。設定読み込み・各マネージャー初期化
├── modules/
│   ├── discord_manager.py       # Discord Bot操作・要約生成・サブ要約分解・Notion投稿制御
│   ├── llm_manager.py           # Gemini API呼び出し（テキスト / JSON応答）
│   └── notion_manager.py        # Notion子ページ取得・マークダウンブロック追記
├── config.json                  # 設定ファイル（手動作成・gitignore対象）
├── last_check.json              # 前回チェック時刻（自動生成・gitignore対象）
├── requirements.txt             # 依存パッケージ
└── README.md                    # このファイル
```

### モジュール詳細

| モジュール | クラス | 役割 |
|---|---|---|
| `modules/discord_manager.py` | `DiscordManager` | Bot接続・メッセージ取得・要約・サブ要約分解・Notion投稿フロー制御 |
| `modules/llm_manager.py` | `LLMManager` | Gemini APIラッパー。`call()` でテキスト生成、`call_json()` でJSON取得 |
| `modules/notion_manager.py` | `NotionManager` | Notion子ページ一覧取得・マークダウン→Notionブロック変換・追記 |

## セットアップ

### 1. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

### 2. Discord Botの作成とサーバーへの招待

1. [Discord Developer Portal](https://discord.com/developers/applications) にアクセス
2. 「New Application」でアプリケーションを作成
3. 「Bot」タブでBotを作成し、トークンを取得
4. 「Bot」タブ → Privileged Gateway Intents で **Message Content Intent** を有効化
5. 「OAuth2」→「URL Generator」で以下を選択:
   - Scopes: `bot`
   - Bot Permissions: `View Channels`, `Read Message History`
6. 生成されたURLをDiscordサーバーの管理者に共有し、Botをサーバーに追加してもらう

### 3. チャンネルIDの取得

BotをサーバーへBotが追加されたら、対象チャンネルのURLからIDを取得します。

```
https://discord.com/channels/{サーバーID}/{チャンネルID}
```

URLの末尾の数値がチャンネルIDです。

### 4. Notionの設定

1. [Notion Integrations](https://www.notion.so/profile/integrations) でインテグレーションを作成しAPIキーを取得
2. 要約を投稿する親ページを作成し、配下にトピック名で子ページを作成する
3. 親ページのインテグレーション連携を有効化（「...」→「コネクト先」）
4. 親ページIDをURLから取得（`notion.so/<page_id>`）

### 5. 設定ファイルの作成

初回実行時にサンプル `config.json` が自動生成されます:

```bash
python main.py
```

または手動で作成:

```json
{
  "bot_token": "YOUR_BOT_TOKEN_HERE",
  "gemini_api_key": "YOUR_GEMINI_API_KEY_HERE",
  "target_channels": [
    123456789012345678
  ],
  "output_dir": "summaries",
  "notion_api_key": "YOUR_NOTION_API_KEY_HERE",
  "notion_page_id": "YOUR_NOTION_PAGE_ID_HERE"
}
```

## 使い方

### 通常実行（新着メッセージを対象）

```bash
python main.py
```

### 全メッセージを対象に実行

```bash
python main.py --all
```

### ヘルプ

```bash
python main.py --help
```

## 機能詳細

### 要約生成（LLMManager → Gemini 2.5 Flash）

`DiscordManager.summarize_messages()` がメッセージ一覧を受け取り、返信関係を付与したテキストを生成してGeminiに送信します。出力例:

```
📋 **#チャンネル名 の要約** (42件のメッセージ)
👥 参加者: Alice, Bob, Charlie
⏰ 期間: 02/15 09:00 - 02/15 18:30

・〇〇について〜〜という結論になった。
・△△の質問に対し■が〜〜と回答した。
```

### トピック分類（decompose_summary）

統合要約をNotionの子ページ名（トピック）に基づいてサブ要約に分解します。

- Q&Aスレッド単位でまとめる
- 同じトピックでも話題が変われば複数サブ要約を出力
- Notionに存在しないトピックラベルは自動除外

出力例（JSON）:

```json
{
  "sub_summaries": [
    {"label": "イベント準備", "summary": "ブースの設営方法について〜〜"},
    {"label": "グッズ販売",   "summary": "在庫管理の方法について〜〜"}
  ]
}
```

### Notion投稿（NotionManager）

各サブ要約はマークダウンをNotionブロックに変換して対応するトピックページの末尾に追記されます。セパレーターと追記日時が自動付与されます。

### 前回チェック時刻の管理

- `last_check.json` に各チャンネルの前回チェック時刻を保存（自動生成）
- 初回実行時は過去24時間のメッセージを取得
- 2回目以降は前回チェック以降の新着メッセージのみ取得

## トラブルシューティング

### Botがメッセージを取得できない

- Botに `View Channels` / `Read Message History` 権限が付与されているか確認
- Developer Portal で **Message Content Intent** が有効化されているか確認

### Gemini API エラー

- `gemini_api_key` が正しいか確認
- API利用制限（クォータ）に達していないか確認
- エラー時は簡易フォーマット（LLMなし）にフォールバックします

### Notionに投稿されない場合

- インテグレーションが対象ページに連携されているか確認
- `notion_page_id` が正しいか確認（URLの末尾32文字）
- 子ページ（トピックページ）が親ページ直下に存在するか確認

## ライセンス

MIT License
