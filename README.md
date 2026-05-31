# Personal Memory Skill

AIエージェント向けの適応型メモリスキル実装です。ユーザーの発話を自動分類し、構造化されたメモリとして永続化します。定型的なタスクが蓄積されると、汎用的で再利用可能なスキルへと昇格させることができます。

## 機能

- **自動分類 (Triage)**: ユーザー入力を「興味」「タスク」「質問」「スキル候補」に自動分類
- **メモリ永続化**: YAMLフロントマターを持つMarkdownとしてメモリを保存
- **重複検出**: タグ類似度とテキスト類似度を組み合わせた重複チェック
- **スキル昇格 (Promotion)**: 繰り返しタスクを汎用スキルへ自動・手動昇格
- **機密情報マスキング**: パスワード、APIキー、ユーザー名、パスなどを自動秘匿化
- **Agent Delegation Mode**: LLM推論をホストエージェントに委譲するゼロ依存設計

## ディレクトリ構造

```text
.
├── skills/
│   └── adaptive-memory/          # 本スキル本体
│       ├── SKILL.md              # スキル仕様・使用方法
│       ├── tools/
│       │   ├── utils.py          # 共有モジュール（パス・インデックス管理）
│       │   ├── categorize.py     # 分類エンジン
│       │   ├── categorize.sh     # 分類シェルラッパー
│       │   ├── write_entry.py    # メモリ書き込みエンジン
│       │   ├── write_entry.sh    # 書き込みシェルラッパー
│       │   ├── retrieve.py       # 検索・重複判定エンジン
│       │   ├── retrieve.sh       # 検索シェルラッパー
│       │   ├── promote.py        # スキル昇格エンジン
│       │   └── promote.sh        # 昇格シェルラッパー
│       └── templates/
│           └── entry_template.md # 新規Entry用雛形
├── tests/
│   └── test_adaptive_memory.py   # 統合テスト
├── pyproject.toml                # プロジェクト設定
└── README.md                     # 本ドキュメント
```

## インストール

[uv](https://docs.astral.sh/uv/) を使用して依存関係をインストールします。

```bash
uv sync
```

## 使用方法

### 1. 分類 (Triage)

```bash
./skills/adaptive-memory/tools/categorize.sh "PythonでCSVの集計処理を自動化したい"
```

### 2. メモリ書き込み (Write Entry)

```bash
./skills/adaptive-memory/tools/write_entry.sh \
  '{"category":"task","tags":["python","csv","automation"],"confidence":0.95}' \
  "PythonでCSVの集計処理を自動化したい"
```

### 3. 検索と重複チェック (Retrieval)

```bash
# 重複チェック
./skills/adaptive-memory/tools/retrieve.sh \
  --check-duplicate "python,csv,automation" \
  "PythonでCSVの集計処理を自動化したい"

# 一般検索
./skills/adaptive-memory/tools/retrieve.sh --category task --days 30 --limit 5 "CSV"
```

### 4. スキル昇格 (Promotion)

```bash
# 自動スキャン＆昇格
./skills/adaptive-memory/tools/promote.sh

# 特定のエントリIDを指定して昇格
# --name で人間が分かりやすいスキル名を指定可能
# スキルは skills/{skill_name}/SKILL.md に配置される
./skills/adaptive-memory/tools/promote.sh \
  --id 20260531-120000-001 \
  --name "CSV集計自動化"
```

## テスト

```bash
uv run python -X utf8 -m unittest discover -s tests
```

## 環境変数

| 変数名 | 説明 | デフォルト |
|--------|------|-----------|
| `PERSONAL_MEMORY_ROOT` | メモリ・スキルの保存先ルート | プロジェクトディレクトリ |

## ライセンス

MIT License

Copyright (c) 2026

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
