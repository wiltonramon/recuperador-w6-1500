"""Testes offline do menu e do preparador. Nenhum roteador é acessado."""
import hashlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

BASE = Path(__file__).resolve().parent

def load(filename, name):
    spec = importlib.util.spec_from_file_location(name, BASE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

prep = load("preparar-firmware.py", "preparador")
menu = load("menu.py", "menu")

class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.base = Path(self.dir.name)
        self.raw = b"recovery-test-image"
        self.offset = 12
        self.header = b"itbs" + b"\0"*8
        self.patches = patch.multiple(
            prep, SIZE=len(self.raw), OFFSET=self.offset,
            SHA256=hashlib.sha256(self.raw).hexdigest().upper()
        )
        self.patches.start()
        self.addCleanup(self.patches.stop)

    def test_relative_name(self):
        f = self.base / "official.bin"
        f.write_bytes(self.header+self.raw)
        out = prep.preparar("official.bin", self.base)
        self.assertEqual(out.read_bytes(), self.raw)

    def test_raw_image(self):
        f = self.base / "raw.bin"
        f.write_bytes(self.raw)
        self.assertEqual(prep.preparar(f,self.base).read_bytes(),self.raw)

    def test_existing_identical(self):
        out = self.base/"W61500.bin"
        out.write_bytes(self.raw)
        self.assertEqual(prep.preparar(out,self.base),out)

    def test_no_overwrite(self):
        out = self.base/"W61500.bin"
        out.write_bytes(b"preserve")
        f = self.base/"image.bin"
        f.write_bytes(self.raw)
        with self.assertRaises(FileExistsError):
            prep.preparar(f,self.base)
        self.assertEqual(out.read_bytes(),b"preserve")

    def test_modified_image(self):
        f = self.base/"image.bin"
        f.write_bytes(b"X"+self.raw[1:])
        with self.assertRaisesRegex(ValueError,"incompat"):
            prep.preparar(f,self.base)
        self.assertFalse((self.base/"W61500.bin").exists())

    def test_empty_path(self):
        with self.assertRaises(ValueError):
            prep.preparar("",self.base)

    def test_wrong_size_and_format(self):
        f = self.base/"image.bin"
        f.write_bytes(b"x")
        with self.assertRaises(ValueError):
            prep.preparar(f,self.base)
        f.write_bytes(b"xxxx"+self.header[4:]+self.raw)
        with self.assertRaises(ValueError):
            prep.preparar(f,self.base)

class MenuTests(unittest.TestCase):
    def test_routing(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(menu,"BASE",Path(d)), \
             patch("builtins.input",side_effect=["1","2","3","4","5","x","0"]), \
             patch.object(menu.subprocess,"run",return_value=subprocess.CompletedProcess([],0)) as run, \
             redirect_stdout(io.StringIO()) as output:
            (Path(d)/"W61500.bin").touch()
            self.assertEqual(menu.main(),0)
            self.assertEqual([c.args[0][1:] for c in run.call_args_list],[
                ["preparar-firmware.py"],
                ["recuperador-w6-1500.py","--diagnostico"],
                ["recuperador-w6-1500.py","W61500.bin"],
                ["recuperador-w6-1500.py","--autoteste"],
            ])
            self.assertIn("LAN 1",output.getvalue())
    def test_missing_firmware(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(menu,"BASE",Path(d)), \
             patch("builtins.input",side_effect=["3","0"]), \
             patch.object(menu.subprocess,"run") as run, redirect_stdout(io.StringIO()):
            self.assertEqual(menu.main(),0)
            run.assert_not_called()

if __name__=="__main__":
    unittest.main(verbosity=2)
