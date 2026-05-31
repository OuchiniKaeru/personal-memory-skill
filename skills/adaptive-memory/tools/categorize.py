import sys
import os
import json
import re
from pathlib import Path

# Add tools directory to path
sys.path.append(str(Path(__file__).resolve().parent))
import utils

# System prompt for LLM triage
SYSTEM_PROMPT = """あなたは優秀なAIメモリ分類アシスタントです。ユーザーの入力テキストを分析し、以下の4つのカテゴリのいずれかに分類してください：
1. 'interest': ユーザーの趣味、好み、関心事、あるいは学びたい・知りたいと思っている事柄。（例: "Pythonが好き", "機械学習に興味がある"）
2. 'task': ユーザーが実行したいアクション、タスクの依頼、成果物の作成、手順の自動化など。（例: "CSVパースのPythonスクリプトを書いて", "CSVの集計処理を自動化したい"）
3. 'question': 概念の定義、仕組み、一般的な手順などについての質問。（例: "REST APIとは？", "Jaccard類似度の計算方法は？"）
4. 'skill_candidate': 繰り返し実行する定型処理、自動化スキルとして保存したいルーチン作業、定期的に実行する指示など。（例: "毎回この手順でデプロイを実行して", "毎週レポートを作成する"）

また、関連する検索タグを最大10個抽出してください（小文字、英数字または日本語、スペースなし、例: ["python", "csv", "データ処理"]）。

出力は必ず以下の構造を持つ有効なJSONオブジェクトにしてください：
{
  "category": "interest" | "task" | "question" | "skill_candidate",
  "tags": ["タグ1", "タグ2", ...],
  "confidence": 0.0 から 1.0 の範囲の浮動小数点数
}
レスポンスには有効なJSONのみを含めてください。Markdownのコードブロック（```json など）は含めないでください。
"""

def triage_with_rules(query: str) -> dict:
    """
    Highly robust rule-based classifier for Japanese and English.
    Acts as a local fallback when not using the main agent's LLM.
    """
    q_lower = query.lower()
    
    # Question patterns
    question_keywords = [
      "what is", "how to", "why did", "where is", "who is", "when does", "difference between",
      "とは", "どうやって", "なぜ", "違い", "なに", "何が", "疑問", "解説", "？", "?"
    ]
    # Task patterns
    task_keywords = [
      "want to", "need to", "have to", "todo", "create", "write", "build", "run", "automate", 
      "please", "can you", "implement", "make",
      "したい", "してほしい", "作成", "開発", "自動化", "実装", "書いて", "ビルド", "実行", "タスク", "TODO", "ください", "してください"
    ]
    # Skill candidate patterns
    skill_keywords = [
      "routine", "repeat", "every day", "regularly", "template", "pattern", "cron", "scheduler",
      "毎回", "定型", "繰り返し", "ルーチン", "定期", "マクロ", "スケジューラ"
    ]
    # Interest patterns
    interest_keywords = [
      "interested in", "love", "like", "favorite", "hobby", "want to learn", "learn about", "study",
      "が好き", "興味", "知りたい", "学びたい", "勉強したい", "お気に入り", "趣味"
    ]
    
    # Count occurrences
    q_score = sum(1 for kw in question_keywords if kw in q_lower)
    t_score = sum(1 for kw in task_keywords if kw in q_lower)
    s_score = sum(1 for kw in skill_keywords if kw in q_lower)
    i_score = sum(1 for kw in interest_keywords if kw in q_lower)
    
    # Add regex weightings
    if re.search(r"\b(how|what|why|who|where|when)\b", q_lower):
        q_score += 2
    if re.search(r"(\?|？)$", q_lower.strip()):
        q_score += 2
    if re.search(r"とは[？?]?$", q_lower.strip()):
        q_score += 3
        
    if re.search(r"\b(automate|script|program|build|deploy)\b", q_lower):
        t_score += 2
    if re.search(r"(たい|ください|ほしい|てー|ておく)$", q_lower.strip()):
        t_score += 2
        
    if re.search(r"\b(every|daily|weekly|monthly|always|repeat)\b", q_lower):
        s_score += 2
    if re.search(r"(毎回|毎週|毎日|毎月|定期的に)", q_lower):
        s_score += 2
        
    if re.search(r"\b(interested|hobby|favorite|like|love)\b", q_lower):
        i_score += 2
    if re.search(r"(興味|好き|趣味|学びたい|勉強)", q_lower):
        i_score += 1
        
    # Determine winning category
    scores = {
        "question": q_score,
        "task": t_score,
        "skill_candidate": s_score,
        "interest": i_score
    }
    
    best_category = "task"
    max_score = 0
    for cat, score in scores.items():
        if score > max_score:
            max_score = score
            best_category = cat
            
    if max_score == 0:
        if "?" in q_lower or "？" in q_lower:
            best_category = "question"
        elif any(w in q_lower for w in ["like", "love", "好き"]):
            best_category = "interest"
        else:
            best_category = "task"
            
    # Extract tags
    tags = []
    eng_words = re.findall(r"\b[a-zA-Z0-9_-]{3,15}\b", q_lower)
    for w in eng_words:
        if w not in ["the", "and", "for", "with", "this", "that", "want", "need", "have", "please", "like", "love"]:
            tags.append(w)
            
    katakana_words = re.findall(r"[\u30a0-\u30ff]+", query)
    for w in katakana_words:
        if len(w) >= 2:
            tags.append(w.lower())
            
    tech_keywords = [
        "python", "javascript", "csv", "excel", "git", "github", "api", "rest", "json", "yaml", "xml", 
        "docker", "kubernetes", "database", "sql", "postgres", "mysql", "sqlite", "react", "nextjs", 
        "html", "css", "bash", "shell", "powershell", "linux", "windows", "macos", "aws", "gcp", "azure",
        "集計", "自動化", "作成", "スクリプト", "マクロ", "開発", "テスト", "監視", "デプロイ"
    ]
    for kw in tech_keywords:
        if kw in q_lower:
            if kw not in tags:
                tags.append(kw)
                
    seen = set()
    final_tags = []
    for t in tags:
        if t not in seen:
            seen.add(t)
            final_tags.append(t)
    final_tags = final_tags[:10]
    
    if not final_tags:
        final_tags = [best_category]
        
    confidence = 0.5 + (min(max_score, 5) * 0.1)
    
    return {
        "category": best_category,
        "tags": final_tags,
        "confidence": round(confidence, 2)
    }

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--get-prompt":
        # Agent delegation mode: Output LLM prompt
        query = " ".join(sys.argv[2:])
        if not query:
            print("Error: No query provided for --get-prompt", file=sys.stderr)
            sys.exit(1)
        # Format a clear instructions + context prompt for the main agent
        prompt = f"{SYSTEM_PROMPT}\n\nUser Input to classify:\n{query}"
        print(prompt)
        sys.exit(0)

    # Standard query mode: rule-based fallback
    query_args = sys.argv[1:]
    query = " ".join(query_args).strip()
    if not query:
        # Read from stdin if no arguments
        query = sys.stdin.read().strip()
        
    if not query:
        print(json.dumps({"error": "Empty query"}, ensure_ascii=False))
        sys.exit(1)
        
    result = triage_with_rules(query)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
