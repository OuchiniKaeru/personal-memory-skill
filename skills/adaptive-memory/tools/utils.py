import os
import json
from pathlib import Path
from difflib import SequenceMatcher

def get_base_dir() -> Path:
    """
    Returns the root directory for personal memory and skills.
    Defaults to the parent directory of 'skills' (the project workspace).
    Can be overridden with the PERSONAL_MEMORY_ROOT environment variable.
    """
    env_root = os.getenv("PERSONAL_MEMORY_ROOT")
    if env_root:
        return Path(env_root).resolve()
    
    # Default to the workspace root: c:\Users\ooa42\Documents\personal-memory-skill
    # The current script is in skills/adaptive-memory/tools/utils.py, so we go up 3 levels
    return Path(__file__).resolve().parents[3]

def get_memories_dir() -> Path:
    return get_base_dir() / "memories" / "corpus"

def get_skills_dir() -> Path:
    return get_base_dir() / "skills"

def ensure_directories():
    """
    Ensures all memories and skill subdirectories exist.
    """
    mem_dir = get_memories_dir()
    categories = ["interest", "task", "question", "skill_candidate", "archived"]
    for cat in categories:
        (mem_dir / cat).mkdir(parents=True, exist_ok=True)
    
    (mem_dir / ".index").mkdir(parents=True, exist_ok=True)
    (get_skills_dir() / "generated-skill").mkdir(parents=True, exist_ok=True)

def get_manifest_path() -> Path:
    return get_memories_dir() / ".index" / "entry_manifest.json"

def read_manifest() -> list:
    manifest_path = get_manifest_path()
    if not manifest_path.exists():
        return []
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def write_manifest(manifest: list):
    manifest_path = get_manifest_path()
    ensure_directories()
    # Atomically write manifest
    temp_path = manifest_path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)
    temp_path.replace(manifest_path)

def update_manifest_entry(entry_metadata: dict):
    """
    Updates or inserts a metadata entry in entry_manifest.json.
    """
    manifest = read_manifest()
    entry_id = entry_metadata.get("id")
    
    # Check if entry already exists in manifest
    updated = False
    for i, entry in enumerate(manifest):
        if entry.get("id") == entry_id:
            manifest[i] = entry_metadata
            updated = True
            break
            
    if not updated:
        manifest.append(entry_metadata)
        
    write_manifest(manifest)

def calculate_jaccard_similarity(tags1: list, tags2: list) -> float:
    """
    Computes Jaccard Similarity between two tag sets.
    """
    if not tags1 or not tags2:
        return 0.0
    set1 = {t.strip().lower() for t in tags1}
    set2 = {t.strip().lower() for t in tags2}
    intersection = len(set1.intersection(set2))
    union = len(set1.union(set2))
    return intersection / union if union > 0 else 0.0

def calculate_text_similarity(str1: str, str2: str) -> float:
    """
    Computes sequence similarity ratio between two strings.
    """
    if not str1 or not str2:
        return 0.0
    return SequenceMatcher(None, str1.strip(), str2.strip()).ratio()

def calculate_duplicate_score(tags1: list, text1: str, tags2: list, text2: str) -> float:
    """
    Weighted similarity score (70% tag similarity, 30% text similarity).
    """
    tag_sim = calculate_jaccard_similarity(tags1, tags2)
    text_sim = calculate_text_similarity(text1, text2)
    return (tag_sim * 0.7) + (text_sim * 0.3)
