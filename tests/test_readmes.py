"""Check the index against temporary local Git repositories."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from execution_receipts.readmes import OWNERS, catalogue


class Readmes(unittest.TestCase):
    def test_tracks_titles_and_paths_only_once(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for repo in ("cylinder_seal", *OWNERS):
                folder = root / repo
                folder.mkdir()
                subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
                (folder / "README.md").write_text("# " + repo, encoding="utf8")
                subprocess.run(["git", "add", "README.md"], cwd=folder, check=True)
                (folder / "readme.txt").write_text("# Untracked", encoding="utf8")
            rail = root / "OpenSourceRail"
            location = rail / "cities/catalogue/west-asia/Iraq/Test City"
            location.mkdir(parents=True)
            (location / "Readme.md").write_text(
                json.dumps("# A title [in brackets]\n\nBody text"), encoding="utf8"
            )
            (location / "readme-coverage.md").write_text("# Coverage")
            subprocess.run(["git", "add", "cities"], cwd=rail, check=True)
            text = catalogue(root)
            self.assertEqual(text, catalogue(root))
            self.assertIn("6 tracked READMEs", text)
            self.assertIn("### cities/catalogue/west-asia", text)
            self.assertIn(r"A title \[in brackets\]", text)
            self.assertIn("Test%20City/Readme.md", text)
            self.assertEqual(text.count("https://github.com/"), 6)
            self.assertNotIn("Untracked", text)
            self.assertNotIn("Coverage", text)
            self.assertNotIn("Body text", text)
