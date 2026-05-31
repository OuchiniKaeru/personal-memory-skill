import sys
import os
import json
import re
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta
import yaml

# Add tools directory to path
sys.path.append(str(Path(__file__).resolve().parent))
import utils

# System prompt for LLM skill generalization
SYSTEM_PROMPT_PROMOTE = """あなたは定型タスクの自動化を専門とするソフトウェアエンジニアです。あなたの目的は、1つ以上の生のユーザータスク記述を分析し、汎用的で再利用可能な自動化手順書（skill.md）を生成することです。

重要な安全規則：
1. 機密データの秘匿化（Redaction）: 個人情報、APIキー、パスワード、具体的なファイルパス、認証情報を含むURL、ユーザー名などは必ず秘匿化し、サニタイズしてください。これらは `{{API_KEY}}`, `{{USER_HOME}}`, `{{DB_PASSWORD}}`, `{{USERNAME}}` などの標準的なプレースホルダーに置き換えてください。
2. パラメータ化: タスク内の動的な変数要素（入力ファイルパス、対象データベース、出力ディレクトリなど）を特定し、「パラメータ (Parameters)」セクションで定義してください。手順やスクリプト内のこれらの変数は、`{{PLACEHOLDER_NAME}}` に置き換えてください。

生成される `SKILL.md` は、必ず以下の構造に従ったMarkdownフォーマットにしてください：
---
name: skill-name
description: skill-description
---

# 目的
スキル化するタスクの目的を簡潔に説明します。

## 概要
タスクの文脈から抽出された、この自動化スキルの機能に関する全体的な説明。

## 必須環境
必要なツールや実行環境（例: Python 3.11+, uv, Node.js）。

## パラメータ (Parameters)
- `{{PARAMETER_NAME}}`: パラメータの説明と目的。

## 手順 (Procedures)
詳細なステップバイステップの手順。

## サンプルスクリプト / 使用例 (Sample Scripts / Usage)
パラメータを環境変数や引数として利用する、再利用可能なテンプレートスクリプト（Python、Bash、またはPowerShell）。ハードコードされた秘密情報や特定の個人環境依存の値を含めないようにしてください。

レスポンスにはMarkdownのコードブロック（```markdown など）で全体を囲まず、生のエディタ向けMarkdown本文のみを出力してください。
"""

def get_iso_timestamp() -> str:
    tz = timezone(timedelta(hours=9))
    return datetime.now(tz).isoformat()

def mask_sensitive_data(text: str) -> str:
    """Masks paths, usernames, hostnames, and credentials from text."""
    if not text:
        return text
        
    # Replace home directory paths
    home_dir = str(Path.home())
    home_dir_posix = home_dir.replace("\\", "/")
    
    # Replace specific user's home directories
    text = text.replace(home_dir, "{{USER_HOME}}")
    text = text.replace(home_dir_posix, "{{USER_HOME}}")
    
    # Mask API Keys
    text = re.sub(r"sk-[a-zA-Z0-9]{32,}", "{{API_KEY}}", text)
    text = re.sub(r"AIza[a-zA-Z0-9_-]{35}", "{{API_KEY}}", text)
    
    # Mask Passwords/Tokens
    text = re.sub(r"(password|passwd|token|secret)\s*[:=]\s*[^\s,\'\"]+", r"\1={{SECRET}}", text, flags=re.IGNORECASE)
    
    # Mask Japanese Passwords
    text = re.sub(r"(パスワード|pass|pw|passwd|password)\s*([はが:=]+)\s*([a-zA-Z0-9_-]+)", r"\1\2{{SECRET}}", text, flags=re.IGNORECASE)
    
    # Mask Usernames
    text = re.sub(r"(ユーザー|ユーザ名|username|user)\s*([はが:=]+)\s*([a-zA-Z0-9_-]+)", r"\1\2{{USERNAME}}", text, flags=re.IGNORECASE)
    
    # Mask IP Addresses
    text = re.sub(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "{{IP_ADDRESS}}", text)
    
    return text

def load_entry_frontmatter(path: Path) -> tuple:
    if not path.exists():
        return {}, ""
    content = path.read_text(encoding="utf-8")
    parts = content.split("---")
    if len(parts) >= 3:
        try:
            return yaml.safe_load(parts[1]), parts[2].strip()
        except Exception:
            pass
    return {}, content

def save_entry_file(path: Path, frontmatter: dict, content_body: str):
    yaml_str = yaml.safe_dump(frontmatter, allow_unicode=True, default_flow_style=False, sort_keys=False)
    file_content = f"---\n{yaml_str}---\n\n{content_body.strip()}\n"
    path.write_text(file_content, encoding="utf-8")

def generate_skill_content_rules(skill_name: str, tasks_data: list) -> str:
    """Highly robust fallback template generator for skill.md without APIs."""
    primary_task = tasks_data[0]
    source_input = primary_task["source_input"]
    
    masked_source = mask_sensitive_data(source_input)
    action_items = primary_task.get("action_items", [])
    action_str = ""
    if action_items:
        for idx, item in enumerate(action_items):
            action_str += f"{idx+1}. {mask_sensitive_data(item)}\n"
    else:
        action_str = "1. 入力パラメーターの確認を行います。\n2. 対象スクリプトを実行し、正常終了を確認します。\n3. 生成されたログや成果物を検証します。\n"
        
    md = f"""---
name: {skill_name}
description: {masked_source}
---

# 目的
このスキルは、以下のタスク手順を自動化・汎用化したものです：
- `{masked_source}`

複数の類似タスクから蓄積された共通パターンに基づいて生成されました。

## 必須環境
- Python 3.11+
- uv (Pythonパッケージマネージャ)
- 関連ライブラリ (環境に応じて設定)

## パラメータ
- `{{INPUT_FILE}}`: 処理対象となる入力ファイルのパス。
- `{{OUTPUT_DIR}}`: 成果物を出力するディレクトリのパス。

## 手順
{action_str}
## サンプルスクリプト / 使用例 (Sample Scripts / Usage)

以下のテンプレートスクリプトを使用して実行できます：

```python
import os
import sys

def main():
    # パラメータを取得
    input_file = os.getenv("INPUT_FILE", "input.csv")
    output_dir = os.getenv("OUTPUT_DIR", "./output")
    
    print(f"[INFO] 処理を開始します。入力ファイル: {{input_file}}")
    print(f"[INFO] 成果物保存先: {{output_dir}}")
    
    # TODO: ここに汎用的な自動化ロジックを実装してください。
    # 例：CSV의 パースや集計など
    
    print("[SUCCESS] 処理が完了しました。")

if __name__ == "__main__":
    main()
```
"""
    return md

def sanitize_skill_name(name: str) -> str:
    """Convert a user-friendly skill name to a filesystem-safe skill_id."""
    safe = name.strip()
    safe = re.sub(r"\s+", "-", safe)
    # Remove filesystem-unsafe characters but keep Japanese and alphanumeric
    safe = re.sub(r'[\\/:*?"<>|]', "", safe)
    # Collapse multiple hyphens
    safe = re.sub(r"-+", "-", safe)
    safe = safe.strip("-")
    return safe or "skill"

def get_skill_id_and_paths(entry_id: str, manifest: list, skill_name: str = None) -> tuple:
    """Helper to determine skill_id and folder paths for promotion."""
    target_item = None
    for item in manifest:
        if item.get("id") == entry_id:
            target_item = item
            break
    if not target_item:
        return None, None, None, None
    
    if skill_name:
        skill_id = sanitize_skill_name(skill_name)
    else:
        target_tags = target_item.get("tags", [])
        cleaned_tags = [re.sub(r"[^a-zA-Z0-9_-]", "", t) for t in target_tags]
        cleaned_tags = [t for t in cleaned_tags if t]
        tag_slug = "-".join(cleaned_tags[:3]) if cleaned_tags else "automation"
        skill_id = f"skill-{tag_slug}"
    
    skills_dir = utils.get_skills_dir()
    skill_folder = skills_dir / skill_id
    counter = 1
    original_skill_id = skill_id
    while skill_folder.exists():
        skill_id = f"{original_skill_id}-{counter}"
        skill_folder = skills_dir / skill_id
        counter += 1
        
    file_path = utils.get_base_dir() / target_item.get("path")
    return skill_id, skill_folder, file_path, target_item

def override_skill_name(skill_content: str, skill_name: str) -> str:
    """Parses YAML frontmatter in skill_content and overrides its name field."""
    parts = skill_content.split("---")
    if len(parts) >= 3:
        try:
            fm = yaml.safe_load(parts[1])
            if isinstance(fm, dict):
                fm["name"] = skill_name
                yaml_str = yaml.safe_dump(fm, allow_unicode=True, default_flow_style=False, sort_keys=False)
                return f"---\n{yaml_str}---\n\n" + "---".join(parts[2:])
        except Exception:
            pass
    return skill_content

def finalize_promotion(entry_id: str, skill_content: str, skill_name: str = None) -> dict:
    """Saves the generated SKILL.md, applies safety masks, and marks entries as promoted."""
    manifest = utils.read_manifest()
    skill_id, skill_folder, file_path, target_item = get_skill_id_and_paths(entry_id, manifest, skill_name)
    
    if not target_item:
        return {"error": f"Entry with ID {entry_id} not found."}
        
    # Override name in frontmatter if skill_name is explicitly passed
    if skill_name:
        skill_content = override_skill_name(skill_content, skill_name)
        
    # Safety mask the final markdown in case LLM left any keys/usernames
    skill_content = mask_sensitive_data(skill_content)
    
    skill_folder.mkdir(parents=True, exist_ok=True)
    skill_md_path = skill_folder / "SKILL.md"
    skill_md_path.write_text(skill_content, encoding="utf-8")
    
    # Collect all similar tasks
    similar_items = []
    target_tags = target_item.get("tags", [])
    
    for item in manifest:
        if item.get("category") == "task" and item.get("id") != entry_id and item.get("status") != "promoted_to_skill":
            tag_sim = utils.calculate_jaccard_similarity(target_tags, item.get("tags", []))
            if tag_sim >= 0.6:
                sim_path = utils.get_base_dir() / item.get("path")
                sim_fm, sim_body = load_entry_frontmatter(sim_path)
                similar_items.append({
                    "id": item["id"],
                    "path": item.get("path"),
                    "item": item,
                    "fm": sim_fm,
                    "body": sim_body,
                    "sim_path": sim_path
                })
                
    # Update target entry
    closed_at = get_iso_timestamp()
    frontmatter, body = load_entry_frontmatter(file_path)
    frontmatter["status"] = "promoted_to_skill"
    frontmatter["skill_id"] = skill_id
    frontmatter["closed_at"] = closed_at
    frontmatter["updated_at"] = closed_at
    save_entry_file(file_path, frontmatter, body)
    
    # Update in manifest
    target_item["status"] = "promoted_to_skill"
    target_item["skill_id"] = skill_id
    target_item["closed_at"] = closed_at
    target_item["updated_at"] = closed_at
    utils.update_manifest_entry(target_item)
    
    # Update similar tasks
    for sim in similar_items:
        sim_fm = sim["fm"]
        sim_fm["status"] = "promoted_to_skill"
        sim_fm["skill_id"] = skill_id
        sim_fm["closed_at"] = closed_at
        sim_fm["updated_at"] = closed_at
        save_entry_file(sim["sim_path"], sim_fm, sim["body"])
        
        sim_item = sim["item"]
        sim_item["status"] = "promoted_to_skill"
        sim_item["skill_id"] = skill_id
        sim_item["closed_at"] = closed_at
        sim_item["updated_at"] = closed_at
        utils.update_manifest_entry(sim_item)
        
    return {
        "status": "promoted",
        "skill_id": skill_id,
        "path": f"skills/generated-skill/{skill_id}/SKILL.md",
        "source_task_id": entry_id,
        "similar_tasks_promoted": len(similar_items),
        "message": f"[PROMOTION] Generated skill {skill_id} from task {entry_id}."
    }

def get_promotion_prompt(entry_id: str) -> str:
    """Prepares the prompts context for the main agent."""
    manifest = utils.read_manifest()
    
    target_item = None
    for item in manifest:
        if item.get("id") == entry_id:
            target_item = item
            break
            
    if not target_item:
        return f"Error: Entry with ID {entry_id} not found."
        
    file_path = utils.get_base_dir() / target_item.get("path")
    frontmatter, body = load_entry_frontmatter(file_path)
    
    similar_items = []
    target_tags = target_item.get("tags", [])
    
    for item in manifest:
        if item.get("category") == "task" and item.get("id") != entry_id and item.get("status") != "promoted_to_skill":
            tag_sim = utils.calculate_jaccard_similarity(target_tags, item.get("tags", []))
            if tag_sim >= 0.6:
                sim_path = utils.get_base_dir() / item.get("path")
                _, sim_body = load_entry_frontmatter(sim_path)
                similar_items.append({
                    "id": item["id"],
                    "source_input": item.get("source_input", ""),
                    "body": sim_body
                })
                
    tasks_context = f"### TASK ENTRY 1 (PRIMARY)\nID: {entry_id}\nSource Query: {target_item.get('source_input')}\nDetails:\n{body}\n\n"
    for idx, sim in enumerate(similar_items):
        tasks_context += f"### TASK ENTRY {idx+2}\nID: {sim['id']}\nSource Query: {sim['source_input']}\nDetails:\n{sim['body']}\n\n"
        
    prompt = f"{SYSTEM_PROMPT_PROMOTE}\n\nPlease generate a reusable SKILL.md based on the following raw tasks:\n\n{tasks_context}"
    return prompt

def promote_entry_fallback(entry_id: str, skill_name: str = None) -> dict:
    """Rule-based local fallback promotion."""
    manifest = utils.read_manifest()
    skill_id, skill_folder, file_path, target_item = get_skill_id_and_paths(entry_id, manifest, skill_name)
    
    if not target_item:
        return {"error": f"Entry with ID {entry_id} not found."}
        
    frontmatter, body = load_entry_frontmatter(file_path)
    tasks_data = [{
        "id": entry_id,
        "source_input": target_item.get("source_input", ""),
        "tags": target_item.get("tags", []),
        "body": body,
        "action_items": frontmatter.get("action_items", [])
    }]
    
    if not skill_name:
        skill_name = skill_id
    skill_content = generate_skill_content_rules(skill_name, tasks_data)
    return finalize_promotion(entry_id, skill_content, skill_name)

def promote_entry(entry_id: str, skill_name: str = None) -> dict:
    """Wrapper for backward compatibility. Calls rule-based fallback promotion."""
    return promote_entry_fallback(entry_id, skill_name)

def main():
    parser = argparse.ArgumentParser(description="Skill Promotion Engine (Task -> Reusable Skill)")
    parser.add_argument("--id", help="Specific task Entry ID to promote")
    parser.add_argument("--name", help="The friendly name of the generated skill (written to YAML frontmatter)")
    parser.add_argument("--get-prompt", action="store_true", help="Agent delegation mode: Get LLM prompt for promotion")
    parser.add_argument("--finalize", action="store_true", help="Agent delegation mode: Finalize promotion with LLM response")
    parser.add_argument("--llm-response", help="The generated SKILL.md content from the agent's LLM")
    parser.add_argument("--auto", action="store_true", default=True, help="Auto-scan and promote eligible task entries")
    
    args = parser.parse_args()
    utils.ensure_directories()
    
    # 1. Agent Delegation - Get Prompt
    if args.get_prompt:
        if not args.id:
            print("Error: --id <entry_id> is required for --get-prompt", file=sys.stderr)
            sys.exit(1)
        prompt = get_promotion_prompt(args.id)
        print(prompt)
        sys.exit(0)
        
    # 2. Agent Delegation - Finalize
    if args.finalize:
        if not args.id:
            print("Error: --id <entry_id> is required for --finalize", file=sys.stderr)
            sys.exit(1)
        if not args.llm_response:
            # Try to read from stdin if not in argument
            llm_text = sys.stdin.read().strip()
        else:
            llm_text = args.llm_response.strip()
            
        if not llm_text:
            print("Error: No LLM response content provided for --finalize", file=sys.stderr)
            sys.exit(1)
            
        result = finalize_promotion(args.id, llm_text, args.name)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0)
        
    # 3. Specific ID promotion fallback
    if args.id:
        result = promote_entry_fallback(args.id, args.name)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0)
        
    # 4. Auto-scan and promote fallback
    manifest = utils.read_manifest()
    promoted_list = []
    
    for item in manifest:
        if (item.get("category") == "task" and 
            item.get("status") != "promoted_to_skill" and 
            (item.get("promotion_score", 0.0) >= 0.8 or item.get("repetition_count", 0) >= 3)):
            
            result = promote_entry_fallback(item["id"])
            if "error" not in result:
                promoted_list.append(result)
                
    if not promoted_list:
        print(json.dumps({"message": "No eligible tasks found for promotion. Tasks require repetition >= 3 or promotion_score >= 0.8."}, ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"promoted": promoted_list}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
