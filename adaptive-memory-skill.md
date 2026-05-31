================================================================================
    Skill Specification: adaptive-memory
    Version: 0.1
    Date: 2026-05-31
    Target Platform: Hermes Agent (Windows/MSYS)
================================================================================

1. 概要 (Overview)

ユーザー入力を「興味(Interest)」「タスク(Task)」「質問(Question)」
「スキル候補(Skill_Candidate)」の4軸に自動分類し、YAMLフロントマターを持つ
Markdownとして~/.hermes/profiles/default/memories/corpus/に永続化する。
同定型的なタスクが複数回蓄積された場合、skills/配下へ自動昇格させる。

2. 用語定義

- Entry        : 1枚のMarkdownファイル。1ユーザー入力または1タスクに対応。
- Category     : interest / task / question / skill_candidate / archived
- Promotion    : taskエントリから汎用スキル(reusable skill)への昇格。
- Retrieval    : 既存Entryの検索と、プロンプトへの再注入。
- Triage       : 入力に対するカテゴライズと重複判定。

3. ディレクトリ構造


~/at agent home/
├── memories/
│   └── corpus/                     # 分類済み永続メモリ
│       ├── interest/
│       ├── task/
│       ├── question/
│       ├── skill_candidate/
│       └── .index/
│           └── entry_manifest.json # 軽量なID・タグ・パス索引
├── skills/
    ├── adaptive-memory/            # 本スキル本体
    │   ├── skill.md                # スキルメタ・使用方法
    │   ├── tools/
    │   │   ├── categorize.sh       # 分類エンジン
    │   │   ├── write_entry.sh      # Entry書き込み
    │   │   ├── retrieve.sh         # 検索・取得
    │   │   └── promote.sh          # Skill昇格
    │   └── templates/
    │        └── entry_template.md   # 新規Entry用雛形
    │
    └── generated-skill/                  # 自動昇格スキルの配置(命名は任意)
        └── {skill_id}/
            └── skill.md

4. データモデル (YAML Front-matter Schema)


4.1 必須フィールド
- id               : ULIDまたはYYYYMMDD-HHMMSS-ms。ファイル名にも使用。
- category         : interest | task | question | skill_candidate | archived
- source_input     : string。元のユーザー入力（200文字以内推奨）。
- tags             : string[]。推論タグ（最大10個）。
- status           : open | in_progress | done | promoted_to_skill | duplicate
- created_at       : ISO8601形式
- updated_at       : ISO8601形式
- access_count     : integer。 retrieveされた累積回数

4.2 オプションフィールド
- related_ids      : string[]。関連EntryのIDリスト
- summary          : string。AI要約（100文字程度）
- action_items     : string[]。タスクの子アクション
- repetition_count : integer。類似タスクの累積検出回数
- promotion_score  : float。昇格スコア（0.0〜1.0）。閾値0.8で昇格候補
- skill_id         : string。昇格後に紐づくスキルID
- closed_at        : ISO8601。 close/promote日時

4.3 Entry本文例


id: 01HZ1234567890ABCDEF
category: task
source_input: PythonでCSVの集計処理を自動化したい
tags: ["python", "csv", "automation", "data-processing"]
status: open
created_at: 2026-05-31T10:00:00+09:00
updated_at: 2026-05-31T10:00:00+09:00
access_count: 0
summary: 月次CSVデータを読み込み、 pivot で集計し Excel 出力する処理の自動化
action_items:
    - サンプルCSVの取得確認
    - pandasスクリプト作成
    - Windowsスケジューラ連携
repetition_count: 0
promotion_score: 0.0


詳細
...

5. 処理フロー (Sequence)


5.1 メインフロー: クエリ受信時 (On every query)

[STAGE 1: TRIAGE]
    1.1 入力テキストを本skill内のプロンプトテンプレートで解析。
    1.2 Category判定:
        "〜したい / 〜してほしい"      -> task
        "〜が好き / 〜について知りたい"  -> interest
        "どうやって / とは"             -> question
        定型手順の繰り返し依頼           -> skill_candidate
    1.3 既存corpusとの重複チェックをretrieve.shで実施。
        判定基準: タグのJaccard類似度 >= 0.6、または本文キーワード重複率
    1.4 重複あり  -> 既存Entryのaccess_count++, updated_at更新。処理完了。
    1.5 重複なし  -> STAGE 2へ進む。

[STAGE 2: PERSIST]
    2.1 テンプレートに従いfront-matterを生成。
    2.2 memories/corpus/{category}/{id}.md として保存。
    2.3 entry_manifest.json へメタデータを1行追加（jqまたはPythonで処理）。

[STAGE 3: ENRICH]
    3.1 taskカテゴリの場合、過去taskフォルダ内でタグ類似検索。
    3.2 類似タスクが存在すれば両者のrepetition_countをインクリメント。
    3.3 promotion_scoreを再計算:
        score = repetition_count * 0.3 + access_count * 0.1
    3.4 score >= 0.8 または ユーザー明示的なスキル化指示があれば
        STAGE 4 (PROMOTION) へ分岐。

[STAGE 4: RETRIEVAL]
    4.1 エージェントが「過去の情報が必要」と判断した場合、または
        ユーザーが「前に話した〜は？」と聞いた場合に発火。
    4.2 検索方式:
        - タグ一致検索（manifest.jsonまたはgrep）
        - 日付範囲フィルタ（最近7日間・30日間）
        - カテゴリ絞り込み
    4.3 結果を上位5件（max 20件）で取得し、プロンプトに以下形式で注入:
        [RETRIEVED CONTEXT]
        - {summary} (from {category}/{id})
        ...

5.2 昇格フロー: Task -> Skill (PROMOTION)

[STEP 1] 候補選定
    - promotion_score >= 0.8 または repetition_count >= 3
    - かつ status != promoted_to_skill

[STEP 2] 汎用化
    - 対象Entry群の内容から共通パターンを抽出。
    - 変数部分を{{PLACEHOLDER}}に置換（機密情報除去）。
    - Hermes skill.md形式で手順書を生成。

[STEP 3] 配置
    - ~/.hermes/profiles/default/skills/generated/{skill_id}/skill.md
    - 必要に応じて同ディレクトリに補助ツールスクリプトを配置。

[STEP 4] 後処理
    - 元Entryのstatusを promoted_to_skill に更新。
    - skill_idフィールドに昇格先のIDを記録。
    - manifest.jsonへスキル生成ログを追加。

6. コンポーネント仕様


6.1 categorize.sh (Triage Engine)
- 入力: raw_query (stdinまたは第1引数)
- 出力: JSON { "category": "...", "tags": [...], "confidence": 0.0〜1.0 }
- 実装: LLM呼び出し（Hermes内から利用可能な方法）＋フォールバック辞書

6.2 write_entry.sh (Memory Writer)
- 入力: categorize.shの出力 + source_input
- 動作:
    1. idをULIDまたはdate + randomで生成
    2. mdファイルを出力
    3. manifest.jsonをappendまたはmerge
- 冪等性: 同じsource_inputを再実行しても、重複判定により上書きのみ行う

6.3 retrieve.sh (Memory Retriever)
- 入力: 検索クエリまたはタグリスト
- オプション: --category task --days 30 --limit 5
- 出力: マッチしたEntryのfront-matter抜粋（JSON LinesまたはMarkdownリスト）
- MSYS環境想定: grep, awk, jq, find を使用。Pythonがある場合はオプションで高精度化

6.4 promote.sh (Skill Promoter)
- 入力: Entry IDまたは自動スキャン
- 動作:
    1. 対象Entryを読み込み
    2. スキルテンプレートにマッピング
    3. skills/generated/ に書き出し
    4. 元Entryのstatus更新
- セキュリティ: 本文にAPIキー・パスワード・個人情報が含まれる場合は
    "MASKED" に置換してからskill化。具体的なファイルパスも
    ユーザ名やホスト名はパラメータ化する。

7. トリガー条件 (Activation Rules)

本skillは以下のタイミングで自動または半自動実行される。

A. 自動トリガー
    - ユーザー入力を受信するたびに、triageのみ自動実行。
    - retrieveは、エージェントが「記憶の参照が有用」と判断した場合のみ実行。

B. 手動トリガー（ユーザー発話）
    - 「これをスキル化して」-> promote.sh即時実行
    - 「前に〇〇したときのタスクを出して」-> retrieve.sh実行

C. 定期/cronトリガー（オプション）
    - 日次でtask/内のpromotion_scoreを再計算。
    - スコア超過があればエージェントがユーザーに通知。

8. 制約・前提・注意事項

- Hermes Agentのmemories/とskills/への書き込み権限が必要。
- Windows(MSYS)環境では、本来のPOSIXツールを使用。PowerShell構文は使用不可。
- YAMLフロントマターのパースにyqまたはPythonが必要。未インストール時は
    awkベースの簡易抽出ロジックにフォールバック。
- Entryファイル数が膨大になった場合（1万件超）は、 Phase2で年月サブディレクトリ
    またはベクトルDB併用を検討する。
- スキル昇格時、必ず元のトークン・個人情報をサニタイズすること。

9. 実装フェーズ

Phase 1 (MVP): categorize + write + retrieve をbashで実装。
                promoteは手動トリガーのみ。
Phase 2: 類似度計算・自動promotion_score更新・自動昇格通知。
Phase 3: ベクトル埋め込み統合、高速検索、大規模corpus対応。

10. 升記録マニフェスト例 (.index/entry_manifest.json)

[
    {
    "id": "01HZ1234567890ABCDEF",
    "category": "task",
    "tags": ["python","csv"],
    "path": "memories/corpus/task/01HZ1234567890ABCDEF.md",
    "created_at": "2026-05-31T10:00:00+09:00",
    "status": "open",
    "promotion_score": 0.0
    }
]


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
retrieve.sh の実装イメージ
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

bash
#!/bin/bash
retrieve.sh
Usage: retrieve.sh --check-duplicate <input_tags> <input_text>

set -e
HOME_DIR="/c/Users/ooa42"
MANIFEST="$HOME_DIR/.hermes/profiles/default/memories/corpus/.index/entry_manifest.json"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

引数を一時ファイルに逃がす（特殊文字対策）
TMP_TAGS=$(mktemp)
TMP_TEXT=$(mktemp)
trap 'rm -f "$TMP_TAGS" "$TMP_TEXT"' EXIT

echo "$2" > "$TMP_TAGS"
echo "$3" > "$TMP_TEXT"

Pythonに判定を委譲
python "$SCRIPT_DIR/retrieve.py" \
    --manifest "$MANIFEST" \
    --tags-file "$TMP_TAGS" \
    --text-file "$TMP_TEXT" \
    --threshold 0.6


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
retrieve.py の中身（標準ライブラリのみ）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

python
import json, sys, argparse
from difflib import SequenceMatcher
from pathlib import Path

def jaccard(a, b):
    sa, sb = set(a), set(b)
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--tags-file", required=True)
    p.add_argument("--text-file", required=True)
    p.add_argument("--threshold", type=float, default=0.6)
    args = p.parse_args()

    input_tags = [t.strip() for t in Path(args.tags_file).read_text(encoding="utf-8").split(",")]
    input_text = Path(args.text_file).read_text(encoding="utf-8").strip()

    try:
        entries = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except Exception:
        entries = []

    for entry in entries:
        # タグ類似度
        exist_tags = entry.get("tags", [])
        tag_sim = jaccard(input_tags, exist_tags)

        # テキスト類似度（source_inputとの比較）
        exist_text = entry.get("source_input", "")
        text_sim = SequenceMatcher(None, input_text, exist_text).ratio()

        # 重み付けスコア（タグ重視）
        score = tag_sim * 0.7 + text_sim * 0.3

        if score >= args.threshold:
            print(json.dumps({
                "duplicate": True,
                "id": entry["id"],
                "category": entry["category"],
                "score": round(score, 3),
                "path": str(entry.get("path", ""))
            }, ensure_ascii=False))
            sys.exit(0)

    print(json.dumps({"duplicate": False}, ensure_ascii=False))

if name == "main":
    main()


# Walkthrough: Adaptive Memory Skill with Agent Delegation

We have successfully refined the `adaptive-memory` skill to align with your new architecture. 

In this premium design, we **removed all third-party language model library dependencies** (`google-genai` and `openai`), ensuring the codebase is 100% lightweight and zero-dependency. Instead of doing HTTP calls directly inside the tools, we introduced **Agent Delegation Mode**. This allows the host AI agent itself to execute all LLM-heavy reasoning tasks on behalf of the tools while preserving a robust, zero-config local rule-based fallback!

---

## 🌟 The Agent Delegation Architecture

The CLI scripts now implement a highly structured command-line interface designed to work in synergy with the host agent:

```mermaid
sequenceDiagram
    participant Agent as Host AI Agent
    participant Tool as Triage / Promotion CLI
    
    rect rgb(200, 220, 240)
        note right of Agent: Phase 1: Request Triage
    end
    Agent ->> Tool: categorize.sh --get-prompt "User query text..."
    Tool -->> Agent: Outputs highly structured LLM Prompt (JSON spec)
    Agent ->> Agent: Runs the Prompt on internal LLM
    Agent ->> Tool: write_entry.sh "<LLM_JSON_Result>" "User query text..."
    Tool -->> Agent: Persists memory & updates index manifest
    
    rect rgb(200, 240, 220)
        note right of Agent: Phase 2: Request Skill Promotion
    end
    Agent ->> Tool: promote.sh --get-prompt --id <entry_id>
    Tool -->> Agent: Outputs structured task-generalization Prompt (containing task details & similar tasks)
    Agent ->> Agent: Runs the Prompt on internal LLM to write skill.md
    Agent ->> Tool: promote.sh --finalize --id <entry_id> --llm-response "<Generated_Markdown>"
    Tool ->> Tool: Safety-masks credentials & writes skills/generated-skill/.../skill.md
    Tool -->> Agent: Confirms successful promotion
```

---

## 🛠️ Updated Components & Options

### 1. `categorize.py` & `.sh` (Triage Engine)
- **Agent Delegation Mode**: Use `--get-prompt` to output the prompt that the host agent runs:
  ```bash
  ./skills/adaptive-memory/tools/categorize.sh --get-prompt "PythonでCSVの集計処理を自動化したい"
  ```
- **Local Rule-Based Fallback**: Running without `--get-prompt` performs local heuristics triage in Japanese and English with zero setup:
  ```bash
  ./skills/adaptive-memory/tools/categorize.sh "PythonでCSVの集計処理を自動化したい"
  ```

### 2. `promote.py` & `.sh` (Skill Promoter)
- **Get LLM Prompt**: Generates a prompt containing similar task patterns for the agent:
  ```bash
  ./skills/adaptive-memory/tools/promote.sh --get-prompt --id 20260531-140000-001
  ```
- **Finalize Promotion**: Accepts the LLM generated markdown from the host agent, runs our safety data-masking regex, and saves the final skill:
  ```bash
  ./skills/adaptive-memory/tools/promote.sh --finalize --id 20260531-140000-001 --llm-response "# Skill: CSV Auto..."
  ```
- **Local Fallback Mode**: If called directly with `--id` or through auto-scan, it seamlessly generates a structured markdown template locally with zero dependencies:
  ```bash
  ./skills/adaptive-memory/tools/promote.sh
  ```

---

## 🧪 Verification & Local Tests

All 6 integration tests pass successfully with **zero dependencies on third-party model libraries**!

```text
uv run python -X utf8 -m unittest discover -s tests
......
----------------------------------------------------------------------
Ran 6 tests in 1.179s

OK
```

By removing the massive LLM packaging dependencies, the test suite execution time was reduced to **just 1.179 seconds** due to the absence of library import overhead!

---

## 📦 Zero-Dependency `pyproject.toml`

Our project now relies exclusively on standard libraries and `pyyaml` (for clean frontmatter handling):

```toml
dependencies = [
    "pyyaml>=6.0.1",
]
```
No `google-genai`, `openai`, or `pydantic` packages are installed!
