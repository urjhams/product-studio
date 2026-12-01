"""Version 3.1.0: the manifests agree, the results document covers the stack, the schema id stays."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import studio  # noqa: E402

MANIFESTS = (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json")


def read(rel: str) -> str:
    return (ROOT / rel).read_text()


class ReleaseTest(unittest.TestCase):
    def test_all_three_manifests_say_3_1_0(self):
        versions = {}
        for rel in MANIFESTS:
            doc = json.loads(read(rel))
            versions[rel] = doc.get("version") or doc["plugins"][0]["version"]
        self.assertEqual(set(versions.values()), {"3.1.0"}, versions)

    def test_the_project_file_schema_id_is_still_version_2(self):
        # A version 2 project file must keep loading.
        self.assertEqual(studio.VERSION, "product-studio/v2")

    def test_results_names_every_layer_of_the_plan(self):
        layers = re.findall(r"^\| (\d\d[a-z]?) \| `v3/", read("docs/v3/plan.md"), re.M)
        results = read("docs/v3/results.md")
        self.assertIn("15a", layers)
        self.assertGreaterEqual(len(layers), 38)
        for layer in layers:
            self.assertRegex(results, re.compile(rf"^\| {layer} \| ", re.M), f"layer {layer} has no row in results.md")

    def test_results_lists_every_open_question_with_its_settling_act(self):
        questions = re.findall(r"^## (Q-\d+)", read("docs/v3/OPEN_QUESTIONS.md"), re.M)
        results = read("docs/v3/results.md")
        self.assertGreaterEqual(len(questions), 33)
        for q in questions:
            self.assertRegex(results, re.compile(rf"^### {q} ", re.M), f"{q} is missing from results.md")
        self.assertEqual(results.count("**Settling act:**"), len(questions))

    def test_results_says_what_was_not_verified(self):
        results = read("docs/v3/results.md")
        for words in ("No model-backed eval ran", "real GitHub", "real sandbox", "simulator", "model switch",
                      "product-studio/v2", "evals/run.py triggers"):
            self.assertIn(words, results)

    def test_the_plan_records_layer_15a(self):
        plan = read("docs/v3/plan.md")
        self.assertIn("| 15a | `v3/15a-p0-review-fixes`", plan)
        self.assertRegex(plan, r"- 2026-11-30, at 035ef54 \(layer 15a")

    def test_the_documents_use_the_prototype_name(self):
        self.assertNotIn("It is an MVP", read("docs/dry-run.md"))
        self.assertIn("land.py checkpoint", read("docs/dry-run.md"))
        self.assertIn("replay prototype", read("evals/README.md"))
        self.assertIn("3.0.0", read("README.md"))

    def test_the_readme_lists_what_a_3_0_0_lock_must_add(self):
        readme = read("README.md")
        self.assertIn("## Migrating from 3.0.0", readme)
        self.assertLess(readme.index("## Migrating from 3.0.0"), readme.index("## Development"))
        section = readme[readme.index("## Migrating from 3.0.0"):readme.index("## Development")]
        for field in ("BH-012", "Return reason", "Deletion test", "First value within", "AI tier", "No AI component.",
                      "Embeds", "Hero: yes", "Licence exception"):
            self.assertIn(field, section)


if __name__ == "__main__":
    unittest.main()
