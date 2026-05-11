# AI Router — 仕様書

ローカルLLM(Ollama)とクラウドLLM(Anthropic API / AWS Bedrock)を手動で切り替えて使える、OpenAI互換のハイブリッドAIルーター。フロントエンド非依存で、SillyTavern / AITuberKit / NeuroChat / OpenAI Python SDK など任意のクライアントから叩ける。

-----

## 1. ゴール

- フロントエンドを選ばない: OpenAI互換 `/v1/chat/completions` を expose
- ローカル / クラウドの経路を設定で切替可能(Phase 1は手動・設定ファイル方式)
- 既存資産(NeuroChat、Ollama、AWS知見)を流用しやすい構成
- 個人利用・1ユーザー前提、Azure VPN内のみで稼働、外部公開なし

## 2. 非ゴール

- マルチテナント、認証、課金処理は実装しない(将来必要なら別途検討)
- 複雑なルーティング自動判定(自動切替はPhase 2以降の拡張余地として残すのみ)
- 音声・長期記憶・配信機能(Phase 3以降)

## 3. 物理構成

|マシン        |役割                 |OS / スペック                              |
|-----------|-------------------|---------------------------------------|
|File Server|ルーターAPI、SQLite、設定  |Linux / Ryzen 5 5600G / 32GB           |
|MainPC     |Ollama サーバー、ローカルLLM|Windows / i7-12700 / 64GB / RTX 5060 Ti|

通信: 内部LAN(Azure VPN内)、HTTP/JSON。File ServerからMainPCの `:11434` を呼ぶ。

## 4. フェーズ分け

### Phase 1(今回のスコープ): ローカルのみで完結

- OpenAI互換エンドポイント(stream / non-stream)
- Ollama プロバイダ
- キャラクター(system prompt)読み込み
- 会話ログ SQLite 保存
- ヘルスチェック・基本統計
- Dockerで一発起動
- pytest によるテスト

API契約ゼロで全機能が動くこと。

### Phase 2(API契約後): クラウド経路追加

- Anthropic API プロバイダ
- AWS Bedrock プロバイダ(東京リージョン、IAM Role 認証)
- 手動切替 admin API(`POST /admin/provider`)
- トークン数 × 単価でコスト計算
- 月次予算上限とアラート(超過時はクラウド経路を遮断 → ローカル fallback)

ルーター内部のプロバイダ抽象は Phase 1 から用意しておき、Phase 2 では追加実装のみ。

### Phase 3(将来): 拡張機能

- STT(Whisper / faster-whisper)・TTS(VOICEVOX / Style-Bert-VITS2)プロキシ
- 長期記憶(Vector RAG、NeuroChat の資産流用)
- SillyTavern / AITuberKit 接続テスト
- 自動ルーティング(コスト・入力長・キーワードベース)

## 5. 技術スタック(Phase 1)

- Python 3.11+
- FastAPI + uvicorn(ASGI、SSEストリーミング対応)
- httpx(Ollama HTTP クライアント、async 対応)
- pydantic v2(設定・OpenAIスキーマ検証)
- structlog(JSON構造化ログ)
- SQLite + SQLModel または SQLAlchemy(会話ログ)
- PyYAML(設定ファイル)
- pytest + pytest-asyncio + httpx test client(テスト)
- Docker + docker-compose(配布・起動)
- パッケージ管理: uv(高速、ロックファイル `uv.lock`)

## 6. ディレクトリ構成

```
ai-router/
├── README.md                  # セットアップ・起動・動作確認手順
├── SPEC.md                    # 本仕様書
├── .claude/
│   └── agents/
│       ├── architect.md       # 設計・仕様解釈担当
│       ├── implementer.md     # コード実装担当
│       ├── tester.md          # テスト担当
│       └── reviewer.md        # 受け入れ基準チェック担当
├── pyproject.toml
├── uv.lock
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── .gitignore
├── config/
│   ├── config.example.yaml
│   └── characters/
│       └── default.yaml       # サンプルキャラ
├── src/
│   └── ai_router/
│       ├── __init__.py
│       ├── main.py            # FastAPIエントリポイント
│       ├── config.py          # pydantic-settings
│       ├── routes/
│       │   ├── __init__.py
│       │   ├── chat.py        # /v1/chat/completions
│       │   ├── models.py      # /v1/models
│       │   └── admin.py       # /healthz, /admin/stats
│       ├── providers/
│       │   ├── __init__.py
│       │   ├── base.py        # Provider Protocol
│       │   └── ollama.py      # Ollama 実装
│       ├── router.py          # active_provider 解決ロジック
│       ├── characters.py      # キャラ YAML ローダー
│       ├── schemas/
│       │   ├── __init__.py
│       │   └── openai.py      # OpenAI互換スキーマ
│       ├── storage/
│       │   ├── __init__.py
│       │   ├── db.py          # SQLite 接続
│       │   └── conversations.py
│       └── observability/
│           ├── __init__.py
│           └── logging.py
├── tests/
│   ├── conftest.py
│   ├── test_chat_endpoint.py
│   ├── test_ollama_provider.py
│   ├── test_router.py
│   └── test_characters.py
└── data/
    └── .gitkeep               # SQLite はここに置く
```

## 7. API仕様

### POST `/v1/chat/completions`

OpenAI Chat Completions 互換。

リクエスト:

```json
{
  "model": "local",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": false,
  "temperature": 0.7,
  "max_tokens": 2048
}
```

- `model` の値で内部的にプロバイダを解決(Phase 1 は実質 `local` のみ)
- `stream: true` で SSE(Server-Sent Events)
- システムプロンプトが指定なしの場合、デフォルトキャラの system prompt を自動注入

レスポンス: OpenAI と同形式(`choices[].message.content`、`usage` フィールド含む)。

### GET `/v1/models`

利用可能なモデル一覧を OpenAI 互換形式で返す。

### GET `/healthz`

プロバイダごとの疎通状態。

```json
{
  "status": "ok",
  "active_provider": "ollama",
  "providers": {
    "ollama": {"reachable": true, "latency_ms": 12}
  }
}
```

### GET `/admin/stats`

日次・月次のリクエスト数・トークン数(Phase 1 はローカルのみなのでコストは0)。

### POST `/admin/provider`(Phase 2)

```json
{"provider": "anthropic"}
```

active_provider をランタイムで切り替え。Phase 1 ではエンドポイントは用意するが 501 を返す。

## 8. 設定ファイル(config.yaml)

```yaml
server:
  host: 0.0.0.0
  port: 8000

active_provider: ollama   # Phase 1 は ollama 固定

providers:
  ollama:
    enabled: true
    base_url: http://mainpc.lan:11434
    model: llama3.3-swallow-8b   # 起動時に存在確認
    timeout_seconds: 120

  anthropic:                # Phase 2
    enabled: false
    api_key_env: ANTHROPIC_API_KEY
    model: claude-sonnet-4-6
    monthly_budget_usd: 30

  bedrock:                  # Phase 2
    enabled: false
    region: ap-northeast-1
    model_id: anthropic.claude-sonnet-4-6-v1:0

characters:
  default: ./config/characters/default.yaml

storage:
  sqlite_path: ./data/router.db

logging:
  level: INFO
  format: json
```

キャラ YAML 例:

```yaml
name: default
display_name: アシスタント
system_prompt: |
  あなたは親しみやすく、技術的な話題に強いアシスタントです。
  日本語で簡潔に答えてください。
```

## 9. 環境変数(.env.example)

```
ROUTER_CONFIG_PATH=./config/config.yaml
LOG_LEVEL=INFO
ANTHROPIC_API_KEY=                    # Phase 2 で使用
AWS_REGION=ap-northeast-1             # Phase 2 で使用
```

## 10. 受け入れ基準(Phase 1)

すべて満たすこと:

1. `docker compose up` で起動完了する
1. OpenAI Python SDK で `base_url` を差し替えて非ストリーム会話が成立する
1. `stream=True` で SSE の差分が逐次返る
1. `messages[0]` に system が無いとき、デフォルトキャラの system prompt が自動注入される
1. 全リクエストが SQLite に `conversations` / `messages` として保存される
1. `GET /healthz` がプロバイダ疎通結果を返す
1. Ollama 側がダウン時、500 ではなく 503 と JSON エラーを返す
1. プロバイダ抽象(`providers/base.py`)を介しており、後から `anthropic.py` / `bedrock.py` を追加するだけで Phase 2 が動く構造になっている
1. `pytest` でテスト全通過、カバレッジ70%以上
1. README に「セットアップ → 起動 → curl で疎通確認」の3ステップが書かれている

## 11. 非機能要件

- ファーストトークン遅延: ローカル経路で2秒以内(モデル起動済みの状態)
- 同時接続: 5セッション以上で破綻しない
- 起動時間: コンテナ起動から readiness までで30秒以内
- ログ: 全リクエスト・レスポンス概要をJSONで吐く(機密値はマスク)

## 12. セキュリティ

- 外部公開しない(リッスンは LAN 範囲のみ、Azure VPN 経由前提)
- 認証なし(個人用、内部ネット限定)
- APIキーは `.env` から読み、設定ファイルに直書きしない
- Phase 2 で Anthropic / Bedrock 連携時、キーをログに出力しないこと

## 13. 開発手順(README用)

```bash
git clone <repo> ai-router && cd ai-router
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env
cp config/config.example.yaml config/config.yaml
# MainPC側で:
#   ollama serve
#   ollama pull llama3.3-swallow-8b
uvicorn ai_router.main:app --reload --port 8000
pytest
```

疎通確認:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"local","messages":[{"role":"user","content":"こんにちは"}]}'
```

## 14. Claude Code への指示(subagent分業)

本プロジェクトは Claude Code の **subagent** 機能を使って役割分業で開発する。
リポジトリ直下に `.claude/agents/` ディレクトリを作成し、以下4つの subagent をmdファイルで定義すること。

### 14.1 ディレクトリ追加

```
ai-router/
├── .claude/
│   └── agents/
│       ├── architect.md
│       ├── implementer.md
│       ├── tester.md
│       └── reviewer.md
```

### 14.2 各エージェントの責務

#### `architect.md` — 設計・仕様解釈

- 役割: SPEC.md を読み解き、実装方針の決定・設計判断・不明点抽出
- 使用ツール: Read, Grep, Glob, Bash (read-only)
- 編集権限: なし(読み取り専用)
- 出力: 設計メモ、実装順序、未決事項リスト
- 起動条件: 新規モジュール着手時、設計判断が必要なとき

#### `implementer.md` — コード実装

- 役割: architect の方針に従ってコード書く
- 使用ツール: Read, Write, Edit, Bash (uv, ruff, mypy)
- 編集権限: `src/`, `config/`, ルートの設定ファイル
- 制約:
  - Phase 1 のみ実装、Phase 2/3 のコードは書かない
  - `providers/base.py` は Protocol で抽象化し、将来の Anthropic / Bedrock 追加に耐える設計
  - 不明点は推測せず `# TODO(spec): 〜` コメントで残す
  - 型ヒント必須(mypy –strict 通過)

#### `tester.md` — テスト作成と実行

- 役割: pytest テスト作成、カバレッジ計測、CI相当のチェック
- 使用ツール: Read, Write, Edit (tests配下のみ), Bash
- 編集権限: `tests/` のみ
- 制約:
  - 全テストが pytest で通過すること
  - カバレッジ 70% 以上(coverage.py で確認)
  - 外部依存(Ollama)は httpx の MockTransport でモック
  - SSEストリーム、エラー系(503)も網羅

#### `reviewer.md` — 受け入れ基準セルフチェック

- 役割: SPEC §10 の受け入れ基準10項目を1つずつ検証
- 使用ツール: Read, Bash (実行・curl確認)
- 編集権限: なし(READMEのチェックリスト更新のみ可)
- 出力: 受け入れ基準ごとの ✅/❌ レポート、失敗時は該当エージェントへの差戻し指示
- 制約:
  - 全項目 ✅ になるまで完了報告しない
  - 失敗があれば implementer / tester に具体的な修正指示を出す

### 14.3 エージェント定義ファイルのフォーマット

各 `.md` は Claude Code の標準フォーマット(YAML frontmatter + 本文)で記述:

```markdown
---
name: architect
description: 設計判断と仕様解釈を担当。新規モジュール着手時に呼び出す。
tools: Read, Grep, Glob, Bash
---

# Architect Agent

あなたは AI Router プロジェクトのアーキテクト担当です。

## 責務
- SPEC.md を正として実装方針を決める
- ...
```

### 14.4 実行フロー(推奨)

1. **architect** に SPEC.md を読ませて Phase 1 の実装計画を立てさせる
1. **implementer** にディレクトリ雛形 → コア機能 → プロバイダ実装の順で書かせる
1. **tester** にテストを並行で書かせる
1. **reviewer** に受け入れ基準を全項目チェックさせる
1. 失敗があれば該当エージェントに差し戻し、全 ✅ で完了

### 14.5 共通ルール(全エージェント)

- README は日本語で記述
- SPEC.md は本ファイルをそのままコピー
- コミットメッセージは Conventional Commits 形式(`feat:`, `fix:`, `test:` など)
- 受け入れ基準 1〜10 を README にチェックリストとして記載
- 不明点は推測で実装せず、`# TODO(spec): 〜` を残して質問
- メイン会話(オーケストレーター)は各 subagent の出力を統合し、ユーザーへの最終報告を担う
