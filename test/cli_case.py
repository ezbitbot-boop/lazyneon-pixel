"""Exercise the same entry point as bin/lnpx, with temporary synthetic inputs."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from lnpx.cli import main
from lnpx.img import open_rgba


class CliCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, image, name="art.png"):
        path = self.root / name
        image.save(path)
        return path

    def cli(self, *args, status=0):
        stream = io.StringIO()
        with redirect_stdout(stream):
            actual = main([str(v) for v in args])
        self.assertEqual(actual, status, stream.getvalue())
        return json.loads(stream.getvalue())

    def result_image(self, *args):
        return open_rgba(self.cli(*args)["output"])
