import os
import unittest
import json
import shutil
import tempfile
from pathlib import Path

# Override PERSONAL_MEMORY_ROOT to a temporary directory for safe testing
TEMP_DIR = tempfile.mkdtemp()
os.environ["PERSONAL_MEMORY_ROOT"] = TEMP_DIR

# Now import the scripts
import sys
# Add tools directory to path
TOOLS_DIR = Path(__file__).resolve().parents[1] / "skills" / "adaptive-memory" / "tools"
sys.path.append(str(TOOLS_DIR))

import utils
import categorize
import write_entry
import retrieve
import promote

class TestAdaptiveMemorySkill(unittest.TestCase):
    def setUp(self):
        # Clear the temp directory before each test
        if os.path.exists(TEMP_DIR):
            shutil.rmtree(TEMP_DIR)
        os.makedirs(TEMP_DIR, exist_ok=True)
        utils.ensure_directories()

    def tearDown(self):
        # Clean up temp directory
        if os.path.exists(TEMP_DIR):
            shutil.rmtree(TEMP_DIR)

    def run_write_entry(self, triage: dict, source_input: str) -> str:
        """Helper to run write_entry.main() and catch SystemExit, returning stdout."""
        sys.argv = ["write_entry.py", json.dumps(triage), source_input]
        from io import StringIO
        old_stdout = sys.stdout
        sys.stdout = StringIO()
        try:
            write_entry.main()
        except SystemExit as e:
            if e.code != 0:
                raise
        finally:
            output_val = sys.stdout.getvalue()
            sys.stdout = old_stdout
        return output_val.strip()

    def test_directory_creation(self):
        """Verifies that all corpus directories are created successfully."""
        base = Path(TEMP_DIR)
        self.assertTrue((base / "memories" / "corpus" / "interest").exists())
        self.assertTrue((base / "memories" / "corpus" / "task").exists())
        self.assertTrue((base / "memories" / "corpus" / "question").exists())
        self.assertTrue((base / "memories" / "corpus" / "skill_candidate").exists())
        self.assertTrue((base / "memories" / "corpus" / ".index").exists())
        self.assertTrue((base / "skills" / "generated-skill").exists())

    def test_rule_based_categorization(self):
        """Tests that the triage rules categorize typical inputs correctly."""
        # 1. Task test
        res_task = categorize.triage_with_rules("PythonでCSVの集計処理を自動化したい")
        self.assertEqual(res_task["category"], "task")
        self.assertIn("python", res_task["tags"])
        self.assertIn("csv", res_task["tags"])
        self.assertIn("自動化", res_task["tags"])
        
        # 2. Question test
        res_quest = categorize.triage_with_rules("REST APIとは何ですか？")
        self.assertEqual(res_quest["category"], "question")
        self.assertIn("api", res_quest["tags"])
        
        # 3. Interest test
        res_interest = categorize.triage_with_rules("機械学習のアルゴリズムに興味があります")
        self.assertEqual(res_interest["category"], "interest")
        self.assertIn("アルゴリズム", res_interest["tags"])
        
        # 4. Skill candidate test
        res_candidate = categorize.triage_with_rules("毎週日曜日の夜に定期レポートを自動送信して")
        self.assertEqual(res_candidate["category"], "skill_candidate")
        self.assertIn("レポート", res_candidate["tags"])

    def test_write_and_retrieve_entry(self):
        """Tests writing a new entry, duplicate checking, and retrieve scoring."""
        # Triage output mocked
        triage = {
            "category": "task",
            "tags": ["python", "csv", "automation"],
            "confidence": 0.95
        }
        source_input = "PythonでCSVの集計処理を自動化したい"
        
        out_str = self.run_write_entry(triage, source_input)
        output = json.loads(out_str)
            
        self.assertEqual(output["status"], "created")
        entry_id = output["id"]
        
        # Verify the file was written
        file_path = Path(TEMP_DIR) / "memories" / "corpus" / "task" / f"{entry_id}.md"
        self.assertTrue(file_path.exists())
        
        # Read the file content
        content = file_path.read_text(encoding="utf-8")
        self.assertIn("category: task", content)
        self.assertIn("PythonでCSVの集計処理を自動化したい", content)
        
        # Verify manifest
        manifest = utils.read_manifest()
        self.assertEqual(len(manifest), 1)
        self.assertEqual(manifest[0]["id"], entry_id)
        
        # Now test DUPLICATE detection with exact text
        out_dup_str = self.run_write_entry(triage, "PythonでCSVの集計処理を自動化したい")
        output_dup = json.loads(out_dup_str)
            
        self.assertEqual(output_dup["status"], "duplicate")
        self.assertEqual(output_dup["id"], entry_id)
        
        # Access count should now be 1 (incremented once due to duplicate check)
        updated_manifest = utils.read_manifest()
        self.assertEqual(updated_manifest[0]["access_count"], 1)

    def test_task_repetition_and_enrichment(self):
        """Tests that multiple similar tasks trigger repetition increments and score updates."""
        triage1 = {"category": "task", "tags": ["python", "csv", "automation", "sales"]}
        triage2 = {"category": "task", "tags": ["python", "csv", "automation", "logs"]}
        triage3 = {"category": "task", "tags": ["python", "csv", "automation", "excel"]}
        
        # Write Task 1
        self.run_write_entry(triage1, "Pythonで売上CSVを自動集計してデータベースに保存するプログラムを実装したい。")
        
        # Write Task 2 (Highly similar tags, but distinct description to avoid duplicate check)
        self.run_write_entry(triage2, "毎日のログCSVをパースし、エラー行を抽出してメール通知するツールを作成してください。")
        
        manifest = utils.read_manifest()
        self.assertEqual(len(manifest), 2)
        
        # Verify both items have repetition count of 1
        self.assertEqual(manifest[0]["repetition_count"], 1)
        self.assertEqual(manifest[1]["repetition_count"], 1)
        
        # promotion score = repetition_count * 0.3 + access_count * 0.1
        self.assertEqual(manifest[0]["promotion_score"], 0.3)
        self.assertEqual(manifest[1]["promotion_score"], 0.3)
        
        # Write Task 3 (Highly similar tags, distinct description)
        self.run_write_entry(triage3, "指定のディレクトリにあるCSVファイルを読み込み、Excelファイルに変換して保存する処理を開発したい。")
        
        manifest = utils.read_manifest()
        self.assertEqual(len(manifest), 3)
        
        # Repetition counts should now be 2 for all three tasks
        self.assertEqual(manifest[0]["repetition_count"], 2)
        self.assertEqual(manifest[1]["repetition_count"], 2)
        self.assertEqual(manifest[2]["repetition_count"], 2)
        
        self.assertEqual(manifest[0]["promotion_score"], 0.6)
        self.assertEqual(manifest[1]["promotion_score"], 0.6)
        self.assertEqual(manifest[2]["promotion_score"], 0.6)

    def test_sensitive_data_masking(self):
        """Tests that credentials, paths, and usernames are masked properly during promotion."""
        raw_text = "パスワードは password=Secret1234 です。ユーザーは ooa42 で、パスは C:\\Users\\ooa42\\Documents です。"
        masked = promote.mask_sensitive_data(raw_text)
        
        self.assertNotIn("Secret1234", masked)
        self.assertNotIn("ooa42", masked)
        self.assertIn("{{SECRET}}", masked)
        self.assertIn("{{USER_HOME}}", masked)
        self.assertIn("{{USERNAME}}", masked)

    def test_promotion_logic(self):
        """Tests the full task -> skill promotion flow."""
        triage1 = {"category": "task", "tags": ["python", "csv", "automation", "sales"]}
        triage2 = {"category": "task", "tags": ["python", "csv", "automation", "logs"]}
        triage3 = {"category": "task", "tags": ["python", "csv", "automation", "excel"]}
        triage4 = {"category": "task", "tags": ["python", "csv", "automation", "cleanup"]}
        
        # Create 4 similar tasks to trigger repetition limit (repetition_count >= 3 triggers promotion score of 0.9 >= 0.8)
        # Note: write_entry will automatically trigger promote when promotion_score >= 0.8
        
        # Task 1
        self.run_write_entry(triage1, "Pythonで売上CSVを自動集計してデータベースに保存するプログラムを実装したい。ユーザーはooa42で、パスワードはSecret123です。")
        
        # Task 2
        self.run_write_entry(triage2, "毎日のログCSVをパースし、エラー行を抽出してメール通知するツールを作成してください。パスワードはSecret123です。")
        
        # Task 3
        # Writing Task 3 will increase repetition of all 3 to 2.
        self.run_write_entry(triage3, "指定 of ディレクトリにあるCSVファイルを読み込み、Excelファイルに変換して保存する処理を開発したい。")
        
        # Let's write Task 4 to push repetition count to 3, which results in promotion_score = 3 * 0.3 = 0.9 >= 0.8
        # This will trigger auto-promotion!
        self.run_write_entry(triage4, "CSVファイルから個人情報を抽出し、マスク処理を自動で行うスクリプトを構築してほしい。ホスト名はtestdb.localです。")
            
        # Verify that a promotion occurred!
        manifest = utils.read_manifest()
        
        # Check that the items are marked as promoted_to_skill in the manifest
        promoted_count = sum(1 for item in manifest if item.get("status") == "promoted_to_skill")
        self.assertTrue(promoted_count >= 1)
        
        # Verify that the generated skill folder and skill.md file exists!
        skills_dir = Path(TEMP_DIR) / "skills"
        # Exclude adaptive-memory and generated-skill folders
        skill_folders = [f for f in skills_dir.iterdir() if f.is_dir() and f.name not in ("adaptive-memory", "generated-skill")]
        self.assertTrue(len(skill_folders) >= 1)
        
        skill_md = skill_folders[0] / "SKILL.md"
        self.assertTrue(skill_md.exists())
        
        # Verify that ooa42 and password secrets are masked in the generated skill.md!
        skill_content = skill_md.read_text(encoding="utf-8")
        self.assertNotIn("ooa42", skill_content)
        self.assertNotIn("Secret123", skill_content)
        self.assertIn("{{USERNAME}}", skill_content)
        self.assertIn("{{SECRET}}", skill_content)

    def test_promotion_with_custom_skill_name(self):
        """Tests that --name parameter creates skill folder with the given name."""
        triage = {"category": "task", "tags": ["python", "csv", "automation"]}
        
        # Write a task
        out_str = self.run_write_entry(triage, "PythonでCSVの集計処理を自動化したい")
        output = json.loads(out_str)
        entry_id = output["id"]
        
        # Promote with a custom skill name
        result = promote.promote_entry_fallback(entry_id, skill_name="CSV集計自動化")
        
        self.assertEqual(result["status"], "promoted")
        self.assertEqual(result["skill_id"], "CSV集計自動化")
        
        # Verify folder was created with the sanitized name
        skills_dir = Path(TEMP_DIR) / "skills"
        skill_folder = skills_dir / "CSV集計自動化"
        self.assertTrue(skill_folder.exists())
        
        # Verify SKILL.md has the custom name in frontmatter
        skill_md = skill_folder / "SKILL.md"
        self.assertTrue(skill_md.exists())
        skill_content = skill_md.read_text(encoding="utf-8")
        self.assertIn("name: CSV集計自動化", skill_content)

if __name__ == "__main__":
    unittest.main()
