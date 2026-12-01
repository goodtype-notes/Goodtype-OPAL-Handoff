"""Regression checks for strict validation and deterministic packaging."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from zipfile import ZipFile

from package import package
from validate import validate


class ValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        manifest, files = validate(report=False)
        self.manifest = copy.deepcopy(manifest)
        self.declaration = json.loads(files["content/handoffs/opal.json"].read_text(encoding="utf-8"))
        for name, path in files.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)

    def save(self, path, data):
        (self.root / path).write_text(json.dumps(data), encoding="utf-8")

    def test_manifest_rejects_privileges_and_locale_mismatch(self):
        mutations = [
            {"commands": [{"id": "run"}]},
            {"permissions": ["handoff-folder", "network"]},
            {"requires": []},
            {"entrypoint": "program.exe"},
            {"strings": {"en": {"name": "Name", "extra": "Extra"}, "de": {"name": "Name"}}},
            {"contents": {"handoffs": ["content/handoffs/../opal.json"]}},
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.save("goodtype-addon.json", self.manifest | mutation)
                with self.assertRaises(ValueError):
                    validate(self.root, report=False)

    def test_declaration_rules(self):
        mutations = [
            {"open": {"url": "http://bildungsportal.sachsen.de/opal/", "label": "openSource"}},
            {"open": {"url": "https://user@bildungsportal.sachsen.de/", "label": "openSource"}},
            {"open": {"url": "https://bildungsportal.sachsen.de/", "label": "missing"}},
            {"subgroup": {"param": "item"}},
            {"file": {"param": "file", "pattern": "any"}},
            {"folder": "../Goodtype"},
            {"title": {"param": "course", "maxLength": 200}},
            {"unknown": True},
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.save("content/handoffs/opal.json", self.declaration | mutation)
                with self.assertRaises(ValueError):
                    validate(self.root, report=False)

    def test_duplicate_keys(self):
        source = (self.root / "goodtype-addon.json").read_text(encoding="utf-8")
        (self.root / "goodtype-addon.json").write_text('{"id": "other",' + source[1:], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            validate(self.root, report=False)

    def test_package_is_reproducible_and_extracted_content_validates(self):
        archive = package()
        expected = hashlib.sha256(archive.read_bytes()).hexdigest()
        package()
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), expected)
        self.assertEqual((archive.parent / "SHA256SUMS").read_text().split()[0], expected)
        with tempfile.TemporaryDirectory() as destination:
            with ZipFile(archive) as zipped:
                self.assertIsNone(zipped.testzip())
                self.assertTrue(all(name.startswith(archive.stem + "/") for name in zipped.namelist()))
                zipped.extractall(destination)
            validate(Path(destination) / archive.stem, report=False)
