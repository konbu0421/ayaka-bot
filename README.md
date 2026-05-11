# AI Router

OpenAI互換のハイブリッドAIルーター。ローカルLLM(Ollama)とクラウドLLM(Anthropic / AWS Bedrock)を手動で切り替えて使える。SillyTavern / AITuberKit / OpenAI Python SDK などあらゆるクライアントから利用可能。

## 受け入れ基準チェックリスト

- [ ] 1. `docker compose up` で起動完了する
- [ ] 2. OpenAI Python SDK で `base_url` を差し替えて非ストリーム会話が成立する
- [ ] 3. `stream=True` で SSE の差分が逐次返る
- [ ] 4. `messages[0]` に system が無いとき、デフォルトキャラの system prompt が自動注入される
- [ ] 5. 全リクエストが SQLite に `conversations` / `messages` として保存される
- [ ] 6. `GET /healthz` がプロバイダ疎通結果を返す
- [ ] 7. Ollama 側がダウン時、500 ではなく 503 と JSON エラーを返す
- [ ] 8. プロバイダ抽象(`providers/base.py`)を介しており、後から `anthropic.py` / `bedrock.py` を追加するだけで Phase 2 が動く構造になっている
- [ ] 9. `pytest` でテスト全通過、カバレッジ70%以上
- [ ] 10. README に「セットアップ → 起動 → curl で疎通確認」の3ステップが書かれている

---

## セットアップ

```bash
# 1. リポジトリをクローンしてディレクトリへ移動
git clone <repo> ai-router && cd ai-router

# 2. 仮想環境を作成して依存をインストール
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# 3. 設定ファイルを準備
cp .env.example .env
cp config/config.example.yaml config/config.yaml
# config/config.yaml の ollama.base_url を MainPC のアドレスに変更してください
# 例: base_url: http://192.168.1.100:11434
```

## 起動

### ローカル起動

```bash
uvicorn ai_router.main:app --reload --port 8000
```

### Docker 起動

```bash
docker compose up
```

## curl で疎通確認

```bash
# 非ストリーム
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"local","messages":[{"role":"user","content":"こんにちは"}]}'

# ストリーム
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  --no-buffer \
  -d '{"model":"local","messages":[{"role":"user","content":"ストリームテスト"}],"stream":true}'

# ヘルスチェック
curl http://localhost:8000/healthz
```

---

## API エンドポイント一覧

| メソッド | パス | 説明 |
|---|---|---|
| POST | `/v1/chat/completions` | OpenAI互換チャット (stream対応) |
| GET | `/v1/models` | 利用可能なモデル一覧 |
| GET | `/healthz` | プロバイダ疎通確認 |
| GET | `/admin/stats` | リクエスト統計 |
| POST | `/admin/provider` | プロバイダ切替 (Phase 2, 現在は 501) |

## OpenAI Python SDK との連携

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="dummy",  # 認証なし
)

response = client.chat.completions.create(
    model="local",
    messages=[{"role": "user", "content": "こんにちは"}],
)
print(response.choices[0].message.content)
```

## テスト実行

```bash
pytest
```

カバレッジレポートが `--cov-report=term-missing` で表示されます。

## ディレクトリ構成

```
ai-router/
├── src/ai_router/       # メインパッケージ
│   ├── main.py          # FastAPIエントリポイント
│   ├── config.py        # pydantic-settings
│   ├── router.py        # プロバイダ解決
│   ├── characters.py    # キャラ YAML ローダー
│   ├── providers/       # LLMバックエンド (base.py, ollama.py)
│   ├── routes/          # APIルート
│   ├── schemas/         # OpenAI互換スキーマ
│   ├── storage/         # SQLite永続化
│   └── observability/   # 構造化ログ
├── tests/               # pytest テスト
├── config/              # 設定ファイル
│   └── characters/      # キャラ YAML
├── data/                # SQLite DB (gitignore済み)
├── .claude/agents/      # Claude Code subagent 定義
├── docker-compose.yml
└── Dockerfile
```

## フェーズロードマップ

| フェーズ | 内容 |
|---|---|
| Phase 1 (現在) | Ollama ローカルLLM、OpenAI互換API、SQLite保存 |
| Phase 2 | Anthropic API、AWS Bedrock、手動切替、コスト管理 |
| Phase 3 | STT/TTS、長期記憶、自動ルーティング |
