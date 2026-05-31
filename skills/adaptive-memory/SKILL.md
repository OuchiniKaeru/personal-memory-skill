---
name: adaptive-memory
description: ユーザーのクエリに対して、都度実行され、AIエージェントのコンテキスト情報を、ユーザー発話の特性（興味、タスク、質問、繰り返し手続き）に応じて自動的に整理・蓄積する。
---
## ディレクトリ構造

```text
skills/adaptive-memory/
├── SKILL.md                 # 本ドキュメント
├── templates/
│   └── entry_template.md    # メモリ用Markdownテンプレート
└── tools/
    ├── utils.py             # 共有Pythonモジュール（類似度・パス・インデックス管理）
    ├── categorize.py        # 分類エンジン（LLM/ルールベース）
    ├── categorize.sh        # 分類シェルラッパー
    ├── write_entry.py       # メモリ書き込み・エンリッチエンジン
    ├── write_entry.sh       # 書き込みシェルラッパー
    ├── retrieve.py          # 検索・重複判定エンジン
    ├── retrieve.sh          # 検索シェルラッパー
    ├── promote.py           # タスク汎用化・スキル昇格エンジン
    └── promote.sh           # 昇格シェルラッパー
```

## 使用方法 (Usage)

### 1. 分類 (Triage / Categorization)

ユーザーの入力を分類し、JSONオブジェクトを返します。

```bash
./tools/categorize.sh "PythonでCSVの集計処理を自動化したい"
```

出力:

```json
{
  "category": "task",
  "tags": ["python", "csv", "automation"],
  "confidence": 0.95
}
```

### 2. メモリ書き込み (Write Entry)

分類情報とクエリを元に、メモリを永続化しインデックスを更新します。

```bash
./tools/write_entry.sh '{"category":"task","tags":["python","csv","automation"],"confidence":0.95}' "PythonでCSVの集計処理を自動化したい"
```

### 3. 検索と重複チェック (Retrieval / Duplicate Check)

クエリの重複チェックまたは検索を行います。

```bash
# 重複チェック
./tools/retrieve.sh --check-duplicate "python,csv,automation" "PythonでCSVの集計処理を自動化したい"

# 一般検索
./tools/retrieve.sh --category task --days 30 --limit 5 "CSV"
```

### 4. スキル昇格 (Promotion)

閾値（重複回数やアクセス回数）を超えたタスクを、変数化・個人情報マスクされた再利用可能なスキルへと昇格させます。

```bash
# 自動スキャン＆昇格
./tools/promote.sh

# 特定のエントリIDを指定して昇格（--name で人間が分かりやすいスキル名を指定可能）
# スキルは skills/{skill_name}/SKILL.md に配置される
./tools/promote.sh --id 20260531-120000-001 --name "CSV集計自動化"
```

## 環境変数 (Environment Variables)

- `PERSONAL_MEMORY_ROOT`: 永続メモリおよび生成スキルの保存先ルートディレクトリを指定します（デフォルトはこのプロジェクトフォルダのパス）。
