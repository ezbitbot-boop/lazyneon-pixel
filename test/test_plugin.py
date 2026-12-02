import argparse
import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

from cli_case import CliCase
from lnpx import __version__
from lnpx.cli import build_parser, main

ROOT = Path(__file__).resolve().parents[1]


class PluginTests(CliCase):
    def test_plugin_version_commands_and_skills(self):
        plugin = json.loads((ROOT / "plugin.json").read_text())
        self.assertEqual(plugin["version"], __version__)
        for prompt in plugin["suggestedPrompts"]:
            name = prompt.split()[0].removeprefix("/")
            self.assertTrue((ROOT / "commands" / (name + ".md")).is_file())
        for name in ("pixel-art", "pixel-routing"):
            doc = (ROOT / "skills" / name / "SKILL.md").read_bytes()
            self.assertIn(f"name: {name}".encode(), doc)
            self.assertLessEqual(len(doc), 20000)

    def test_manifest_matches_cli_and_every_help(self):
        manifest = self.cli("tools")
        self.assertEqual(manifest, json.loads((ROOT / "tools/manifest.json").read_text()))
        commands = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
        self.assertEqual({tool["command"].split()[1] for tool in manifest["tools"]}, set(commands))
        for command in commands:
            out = io.StringIO()
            with redirect_stdout(out), self.assertRaises(SystemExit) as exit_status:
                main([command, "--help"])
            self.assertEqual(exit_status.exception.code, 0)
            self.assertIn(f"usage: lnpx {command}", out.getvalue())

    def test_launcher_from_outside_package_directory(self):
        res = subprocess.run([sys.executable, ROOT / "bin/lnpx", "contrast", "#000", "#fff"],
                             cwd=self.root, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(res.stdout)["pairs"][0]["ratio"], 21)
