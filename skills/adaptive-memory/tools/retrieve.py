import sys
import os
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
import yaml

# Add tools directory to path
sys.path.append(str(Path(__file__).resolve().parent))
import utils

def get_iso_timestamp() -> str:
    tz = timezone(timedelta(hours=9))
    return datetime.now(tz).isoformat()

def load_entry_frontmatter(path: Path) -> dict:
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
    path.parent.mkdir(parents=True, exist_ok=True)
    yaml_str = yaml.safe_dump(frontmatter, allow_unicode=True, default_flow_style=False, sort_keys=False)
    file_content = f"---\n{yaml_str}---\n\n{content_body.strip()}\n"
    path.write_text(file_content, encoding="utf-8")

def parse_iso_datetime(iso_str: str) -> datetime:
    # Quick parse for ISO8601 with timezone (e.g. 2026-05-31T10:00:00+09:00)
    # Python 3.11+ datetime.fromisoformat handles this perfectly
    try:
        return datetime.fromisoformat(iso_str)
    except Exception:
        # Fallback if there's any parsing issue
        return datetime.now(timezone.utc)

def main():
    parser = argparse.ArgumentParser(description="Memory Retrieval and Duplicate Check Engine")
    parser.add_argument("--check-duplicate", nargs=2, metavar=("TAGS", "TEXT"), help="Run in duplicate check mode with comma-separated tags and input text")
    parser.add_argument("--category", help="Filter by category (interest, task, question, skill_candidate)")
    parser.add_argument("--days", type=int, help="Filter entries created in the last N days")
    parser.add_argument("--limit", type=int, default=5, help="Maximum number of results to return (max 20)")
    parser.add_argument("--threshold", type=float, default=0.6, help="Similarity threshold for duplicate checking")
    parser.add_argument("--format", choices=["json", "markdown"], default="json", help="Output format: json (JSON Lines) or markdown (readable list)")
    parser.add_argument("query", nargs="*", help="Search terms or tags")
    
    args = parser.parse_args()
    
    # 1. Duplicate check mode
    if args.check-duplicate or (len(sys.argv) > 1 and sys.argv[1] == "--check-duplicate"):
        # Handle the duplicate check arguments properly
        # Since we use parser, args.check_duplicate will contain the list of two arguments
        if args.check_duplicate:
            tags_arg, text_arg = args.check_duplicate
        else:
            # Fallback if parsed directly as raw argv
            tags_arg = sys.argv[2]
            text_arg = sys.argv[3]
            
        # Parse tags
        if tags_arg.startswith("[") and tags_arg.endswith("]"):
            try:
                input_tags = json.loads(tags_arg)
            except Exception:
                input_tags = [t.strip() for t in tags_arg[1:-1].split(",") if t.strip()]
        else:
            input_tags = [t.strip() for t in tags_arg.split(",") if t.strip()]
            
        input_text = text_arg.strip()
        
        manifest = utils.read_manifest()
        
        for entry in manifest:
            exist_tags = entry.get("tags", [])
            tag_sim = utils.calculate_jaccard_similarity(input_tags, exist_tags)
            
            exist_text = entry.get("source_input", "")
            text_sim = SequenceMatcher(None, input_text, exist_text).ratio()
            
            # Weighted score: 70% tags, 30% text
            score = (tag_sim * 0.7) + (text_sim * 0.3)
            
            if score >= args.threshold:
                print(json.dumps({
                    "duplicate": True,
                    "id": entry["id"],
                    "category": entry["category"],
                    "score": round(score, 3),
                    "path": str(entry.get("path", "")).replace("\\", "/")
                }, ensure_ascii=False))
                sys.exit(0)
                
        print(json.dumps({"duplicate": False}, ensure_ascii=False))
        sys.exit(0)
        
    # 2. General Search Mode
    query_str = " ".join(args.query).strip()
    manifest = utils.read_manifest()
    
    # Filter by category
    filtered = manifest
    if args.category:
        filtered = [item for item in filtered if item.get("category") == args.category]
        
    # Filter by days
    if args.days:
        now_dt = datetime.now(timezone.utc)
        cutoff_dt = now_dt - timedelta(days=args.days)
        
        filtered_by_date = []
        for item in filtered:
            created_str = item.get("created_at")
            if created_str:
                created_dt = parse_iso_datetime(created_str)
                if created_dt >= cutoff_dt:
                    filtered_by_date.append(item)
            else:
                filtered_by_date.append(item)
        filtered = filtered_by_date
        
    # Score each matching entry against query
    results = []
    query_tags = [t.strip().lower() for t in query_str.split() if t.strip()]
    
    for item in filtered:
        exist_tags = item.get("tags", [])
        exist_text = item.get("source_input", "")
        
        # Calculate search similarity
        # If no query specified, score is based on recency/relevance
        if not query_str:
            score = 1.0
        else:
            # Compute similarity
            tag_sim = utils.calculate_jaccard_similarity(query_tags, exist_tags)
            text_sim = utils.calculate_text_similarity(query_str, exist_text)
            
            # Substring match bonus
            sub_sim = 0.0
            if query_str.lower() in exist_text.lower():
                sub_sim = 0.5
            
            score = (tag_sim * 0.5) + (text_sim * 0.3) + (sub_sim * 0.2)
            
        if score > 0.0:
            results.append((score, item))
            
    # Sort by score descending, then by created_at descending
    results.sort(key=lambda x: (x[0], x[1].get("created_at", "")), reverse=True)
    
    # Limit
    limit = min(max(args.limit, 1), 20)
    top_results = results[:limit]
    
    # Increment access counts of retrieved entries and update manifest!
    updated_manifest_items = []
    
    for score, item in top_results:
        item_id = item["id"]
        rel_path = item.get("path")
        file_path = utils.get_base_dir() / rel_path
        
        if file_path.exists():
            frontmatter = load_entry_frontmatter(file_path)
            if frontmatter:
                # Increment access count
                frontmatter["access_count"] = frontmatter.get("access_count", 0) + 1
                frontmatter["updated_at"] = get_iso_timestamp()
                
                # Re-calculate promotion score for tasks
                if frontmatter.get("category") == "task":
                    rep = frontmatter.get("repetition_count", 0)
                    acc = frontmatter["access_count"]
                    frontmatter["promotion_score"] = round(rep * 0.3 + acc * 0.1, 2)
                    
                # Update item metadata in memory for printing
                item["access_count"] = frontmatter["access_count"]
                item["updated_at"] = frontmatter["updated_at"]
                if frontmatter.get("category") == "task":
                    item["promotion_score"] = frontmatter["promotion_score"]
                    
                # Get body
                content_str = file_path.read_text(encoding="utf-8")
                parts = content_str.split("---")
                body = parts[2] if len(parts) >= 3 else ""
                
                # Save updated file
                save_entry_file(file_path, frontmatter, body)
                
                # Update the manifest entry
                utils.update_manifest_entry(item)
                
        updated_manifest_items.append((score, item))
        
    # Output formatting
    if args.format == "markdown":
        if not updated_manifest_items:
            print("No matching memories found.")
        else:
            print("[RETRIEVED CONTEXT]")
            for score, item in updated_manifest_items:
                summary = item.get("source_input", "")[:100]
                category = item.get("category", "")
                item_id = item.get("id", "")
                print(f"- {summary} (from {category}/{item_id}, score: {round(score, 2)})")
    else:
        # JSON output (JSON Lines for matching items)
        for score, item in updated_manifest_items:
            out_item = {
                "score": round(score, 3),
                "id": item["id"],
                "category": item["category"],
                "tags": item.get("tags", []),
                "path": str(item.get("path", "")).replace("\\", "/"),
                "created_at": item.get("created_at"),
                "status": item.get("status"),
                "source_input": item.get("source_input"),
                "access_count": item.get("access_count", 0),
                "promotion_score": item.get("promotion_score", 0.0)
            }
            print(json.dumps(out_item, ensure_ascii=False))

if __name__ == "__main__":
    main()
