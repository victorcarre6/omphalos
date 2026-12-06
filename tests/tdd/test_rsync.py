import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "rsync.sh"


class RsyncTests(unittest.TestCase):
    def test_delete_keeps_target_secrets_and_skips_lab(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            target = Path(folder) / "target"

            # dépôt minimal : script, config locale, suivi interne
            (source / "config").mkdir(parents=True)
            (source / "lab").mkdir()
            shutil.copy(SCRIPT, source / "rsync.sh")
            (source / "rsync.local.conf").write_text(f"{target}/\n", encoding="utf-8")
            (source / "config" / "x.local.toml").write_text("a = 1\n", encoding="utf-8")
            (source / "lab" / "notes.md").write_text("interne\n", encoding="utf-8")
            (source / "app.py").write_text("print()\n", encoding="utf-8")

            # cible : secrets propres à l'hôte et un fichier périmé
            target.mkdir()
            (target / ".env").write_text("TOKEN=x\n", encoding="utf-8")
            (target / "hote.local.toml").write_text("b = 2\n", encoding="utf-8")
            (target / "stale.py").write_text("old\n", encoding="utf-8")

            subprocess.run(["sh", str(source / "rsync.sh")], check=True, capture_output=True)

            self.assertTrue((target / ".env").exists())
            self.assertTrue((target / "hote.local.toml").exists())
            self.assertEqual((target / "config" / "x.local.toml").read_text(encoding="utf-8"), "a = 1\n")
            self.assertTrue((target / "app.py").exists())
            self.assertFalse((target / "lab").exists())
            self.assertFalse((target / "rsync.local.conf").exists())
            self.assertFalse((target / "stale.py").exists())


if __name__ == "__main__":
    unittest.main()
