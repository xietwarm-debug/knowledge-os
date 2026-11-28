"""Check delivered Obsidian definitions, including the former parse regressions."""
import json
from pathlib import Path
import re
import unittest

from services.lab_bases import make_bases

ROOT = Path(__file__).resolve().parents[1]


class NativeBasesTests(unittest.TestCase):
    def test_every_shipped_view_matches_generation_and_has_typed_sort_and_group(self):
        registry = json.loads((ROOT / "config/taxonomy_registry.v1.json").read_text(encoding="utf8"))
        generated = make_bases(registry)
        self.assertEqual(19, len(generated))
        for vault in ("vault-lab-template", "Knowledge-OS-Lab"):
            files = list((ROOT / vault / "Bases").glob("*.base"))
            self.assertEqual(set(generated), {p.stem for p in files})
            for path in files:
                spec = json.loads(path.read_text(encoding="utf8"))
                self.assertEqual(generated[path.stem], spec, path)
                for view in spec["views"]:
                    for rule in view.get("sort", []) + ([view["groupBy"]] if "groupBy" in view else []):
                        self.assertIn(rule["direction"], ("ASC", "DESC"))
                        self.assertIn(rule["property"], spec["properties"])
                    for column in view["order"]:
                        self.assertIn(column, spec["properties"])
                        self.assertRegex(spec["properties"][column]["displayName"], r"[\u3400-\u9fff]")

    def test_embed_targets_resolve_inside_both_vaults(self):
        for vault in ("vault-lab-template", "Knowledge-OS-Lab"):
            root = ROOT / vault
            references = set()
            for directory in ("World", "Dashboards"):
                for page in (root / directory).glob("*.md"):
                    for target in re.findall(r"!\[\[([^\]#|]+\.base)(?:#[^\]]+)?\]\]", page.read_text(encoding="utf8")):
                        self.assertNotIn("..", Path(target).parts, page)
                        self.assertTrue((root / target).is_file(), (page, target))
                        references.add(Path(target).stem)
            self.assertTrue({f"D{i:02}" for i in range(1, 13)} <= references)
