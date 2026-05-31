import sys
import os
import json
import yaml
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Add tools directory to path
sys.path.append(str(Path(__file__).resolve().parent))
import utils

def get_iso_timestamp() -> str:
    # Local Japanese time (JST = UTC+9) or system local time with timezone
    tz = timezone(timedelta(hours=9))
    return datetime.now(tz).isoformat()

def generate_id() -> str:
    # Format YYYYMMDD-HHMMSS-fff
    tz = timezone(timedelta(hours=9))
    now = datetime.now(tz)
    return now.strftime("%Y%m%d-%H%M%S-%f")[:-3]

def load_entry_frontmatter(path: Path) -> dict:
    """Parses YAML frontmatter from a Markdown memory file."""
    if not path.exists():
        return {}
    content = path.read_text(encoding="utf-8")
    parts = content.split("---")
    if len(parts) >= 3:
        try:
            return yaml.safe_load(parts[1])
        except Exception:
            pass
    return {}

def save_entry_file(path: Path, frontmatter: dict, content_body: str):
    """Saves frontmatter and content body back to a Markdown memory file."""
    # Ensure parent dir exists
    path.parent.mkdir(parents=True, exist_ok=True)
    yaml_str = yaml.safe_dump(frontmatter, allow_unicode=True, default_flow_style=False, sort_keys=False)
    # Write cleanly with standard markdown format
    file_content = f"---\n{yaml_str}---\n\n{content_body.strip()}\n"
    path.write_text(file_content, encoding="utf-8")

def main():
    if len(sys.argv) < 3:
        print(json.dumps({"error": "Usage: write_entry.py <categorize_json> <source_input>"}, ensure_ascii=False))
        sys.exit(1)
        
    try:
        triage = json.loads(sys.argv[1])
    except Exception as e:
        print(json.dumps({"error": f"Invalid triage JSON: {str(e)}"}, ensure_ascii=False))
        sys.exit(1)
        
    source_input = sys.argv[2].strip()
    category = triage.get("category", "task")
    tags = triage.get("tags", [category])
    
    # 1. Check for duplicates in the existing corpus
    utils.ensure_directories()
    manifest = utils.read_manifest()
    
    duplicate_found = False
    duplicate_entry = None
    
    for item in manifest:
        exist_tags = item.get("tags", [])
        exist_text = item.get("source_input", "")
        
        tag_sim = utils.calculate_jaccard_similarity(tags, exist_tags)
        text_sim = utils.calculate_text_similarity(source_input, exist_text)
        score = utils.calculate_duplicate_score(tags, source_input, exist_tags, exist_text)
        
        # Mathematically robust duplicate detection:
        # A query is a duplicate only if the overall weighted score >= 0.8
        # OR if they share similar tags (>= 0.6) AND have highly similar wording (>= 0.6).
        if score >= 0.8 or (tag_sim >= 0.6 and text_sim >= 0.6):
            duplicate_found = True
            duplicate_entry = item
            break
            
    if duplicate_found and duplicate_entry:
        # STAGE 1.4: Duplicate handling
        exist_id = duplicate_entry["id"]
        exist_cat = duplicate_entry["category"]
        
        # Path to file
        relative_path = duplicate_entry.get("path")
        file_path = utils.get_base_dir() / relative_path
        
        # Load and update file
        frontmatter = load_entry_frontmatter(file_path)
        if frontmatter:
            # Update access count and updated_at
            frontmatter["access_count"] = frontmatter.get("access_count", 0) + 1
            frontmatter["updated_at"] = get_iso_timestamp()
            
            # Re-calculate promotion score for tasks
            if exist_cat == "task":
                rep_count = frontmatter.get("repetition_count", 0)
                acc_count = frontmatter["access_count"]
                frontmatter["promotion_score"] = round(rep_count * 0.3 + acc_count * 0.1, 2)
                
            # Get body
            content_str = file_path.read_text(encoding="utf-8")
            parts = content_str.split("---")
            body = parts[2] if len(parts) >= 3 else ""
            
            # Save updated file
            save_entry_file(file_path, frontmatter, body)
            
            # Update manifest entry
            duplicate_entry["access_count"] = frontmatter["access_count"]
            duplicate_entry["updated_at"] = frontmatter["updated_at"]
            if exist_cat == "task":
                duplicate_entry["promotion_score"] = frontmatter["promotion_score"]
                
            utils.update_manifest_entry(duplicate_entry)
            
            # Return duplicate metadata
            print(json.dumps({
                "status": "duplicate",
                "id": exist_id,
                "category": exist_cat,
                "path": str(relative_path),
                "promotion_score": duplicate_entry.get("promotion_score", 0.0)
            }, ensure_ascii=False, indent=2))
            
            # Auto-promote check
            if exist_cat == "task" and duplicate_entry.get("promotion_score", 0.0) >= 0.8:
                # We can trigger auto promotion in background or main thread
                # Let's import promote inside to avoid circular reference
                from promote import promote_entry
                promote_result = promote_entry(exist_id)
                if promote_result:
                    # Refresh manifest
                    pass
            
            sys.exit(0)
            
    # 2. Duplicate NOT found -> STAGE 2: PERSIST
    new_id = generate_id()
    created_at = get_iso_timestamp()
    
    # Structure default fields
    summary = source_input[:80] + ("..." if len(source_input) > 80 else "")
    
    frontmatter = {
        "id": new_id,
        "category": category,
        "source_input": source_input,
        "tags": tags,
        "status": "open",
        "created_at": created_at,
        "updated_at": created_at,
        "access_count": 0,
        "summary": summary,
        "action_items": [],
        "repetition_count": 0,
        "promotion_score": 0.0,
        "skill_id": "",
        "closed_at": ""
    }
    
    # Body details
    body = f"# {summary}\n\n## 元の入力 / Source Input\n{source_input}\n\n## 詳細 / Details\n自動的に分類されたメモリ項目です。関連するログやメモはここに追記してください。\n"
    
    relative_file_path = Path("memories") / "corpus" / category / f"{new_id}.md"
    absolute_file_path = utils.get_base_dir() / relative_file_path
    
    # Save the Markdown file
    save_entry_file(absolute_file_path, frontmatter, body)
    
    # 3. STAGE 3: ENRICH (Repetition scanning for tasks)
    if category == "task":
        repetition_count = 0
        similar_ids = []
        
        # Look for other tasks with high tag similarity in manifest
        for item in manifest:
            if item.get("category") == "task" and item.get("id") != new_id:
                exist_tags = item.get("tags", [])
                tag_sim = utils.calculate_jaccard_similarity(tags, exist_tags)
                
                # If tags match significantly, we flag as repetition
                if tag_sim >= 0.6:
                    repetition_count += 1
                    similar_ids.append(item.get("id"))
                    
        if repetition_count > 0:
            # We increment repetition count on the new task
            frontmatter["repetition_count"] = repetition_count
            frontmatter["promotion_score"] = round(repetition_count * 0.3, 2)
            
            # Save new task changes
            save_entry_file(absolute_file_path, frontmatter, body)
            
            # Now we update all similar existing tasks!
            for sim_id in similar_ids:
                for item in manifest:
                    if item.get("id") == sim_id:
                        sim_path = utils.get_base_dir() / item.get("path")
                        sim_frontmatter = load_entry_frontmatter(sim_path)
                        if sim_frontmatter:
                            sim_frontmatter["repetition_count"] = sim_frontmatter.get("repetition_count", 0) + 1
                            sim_acc = sim_frontmatter.get("access_count", 0)
                            sim_rep = sim_frontmatter["repetition_count"]
                            sim_frontmatter["promotion_score"] = round(sim_rep * 0.3 + sim_acc * 0.1, 2)
                            sim_frontmatter["updated_at"] = get_iso_timestamp()
                            
                            # Get existing body
                            content_str = sim_path.read_text(encoding="utf-8")
                            parts = content_str.split("---")
                            sim_body = parts[2] if len(parts) >= 3 else ""
                            
                            save_entry_file(sim_path, sim_frontmatter, sim_body)
                            
                            # Update in manifest memory
                            item["repetition_count"] = sim_frontmatter["repetition_count"]
                            item["promotion_score"] = sim_frontmatter["promotion_score"]
                            item["updated_at"] = sim_frontmatter["updated_at"]
                            utils.update_manifest_entry(item)
                            
                            # Auto-promote check on similar item
                            if sim_frontmatter["promotion_score"] >= 0.8:
                                from promote import promote_entry
                                promote_entry(sim_id)

    # 4. Write manifest entry
    manifest_metadata = {
        "id": new_id,
        "category": category,
        "tags": tags,
        "path": str(relative_file_path).replace("\\", "/"), # POSIX paths in manifest
        "created_at": created_at,
        "updated_at": created_at,
        "status": "open",
        "source_input": source_input,
        "access_count": 0,
        "repetition_count": frontmatter.get("repetition_count", 0),
        "promotion_score": frontmatter.get("promotion_score", 0.0)
    }
    
    utils.update_manifest_entry(manifest_metadata)
    
    # 5. Output new entry status
    print(json.dumps({
        "status": "created",
        "id": new_id,
        "category": category,
        "path": str(relative_file_path).replace("\\", "/"),
        "promotion_score": frontmatter.get("promotion_score", 0.0)
    }, ensure_ascii=False, indent=2))
    
    # Auto-promote check for the new task itself
    if category == "task" and frontmatter.get("promotion_score", 0.0) >= 0.8:
        from promote import promote_entry
        promote_entry(new_id)

if __name__ == "__main__":
    main()
