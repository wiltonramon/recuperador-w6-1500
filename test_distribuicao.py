"""Regressão de identificação, preparação e menu, sem acesso ao roteador."""
from contextlib import redirect_stdout
from dataclasses import replace
import io
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import firmware_w61500 as fw
import menu

from test_support import load_script
prep = load_script("preparar-firmware.py", "preparador")

def synthetic(profile, kernel_size, root_size, offset):
    # A assinatura SquashFS é compensada para produzir checksum 0.
    kernel = bytes(kernel_size)
    root = b"hsqs" + bytes(root_size-6)
    root += struct.pack(">H", (-fw.checksum16(root)) & 0xffff)
    raw = (
        struct.pack(">4sIII", b"cr6c", 0x80a00000, 0x900000, kernel_size) + kernel
        + struct.pack(">4sIII", b"r6cr", 0x2d0000, 0xe00000, root_size) + root
    )
    prefix = bytearray(offset)
    prefix[:4] = b"itbs"
    v = profile.version.rsplit(".",1)[0].encode("ascii")
    prefix[6:6+len(v)] = v
    prefix[70:77] = b"W6-1500"
    original = bytes(prefix) + raw
    p = replace(profile, original_size=len(original), image_size=len(raw),
                original_sha256=fw.sha256(original), image_sha256=fw.sha256(raw),
                kernel_size=kernel_size, rootfs_size=root_size, offset=offset)
    return p, original, raw


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.base = Path(self.dir.name)
        self.samples = [
            synthetic(fw.PROFILES[0], 4, 8, 100),
            synthetic(fw.PROFILES[1], 10, 14, 120),
        ]
        profiles = tuple(p for p, _, _ in self.samples)
        self.patches = patch.object(fw, "PROFILES", profiles)
        self.patches.start()
        self.addCleanup(self.patches.stop)
        self.log = lambda _: None

    def write(self, name, data):
        f = self.base / name
        f.write_bytes(data)
        return f

    def test_relative_name_both_versions(self):
        for p, original, raw in self.samples:
            with self.subTest(p=p.version):
                f = self.write(p.original_name, original)
                out = prep.preparar(f.name, self.base, log=self.log)
                self.assertEqual(out.name, p.recovery_name)
                self.assertEqual(out.read_bytes(), raw)
                self.assertEqual(f.read_bytes(), original)

    def test_raw_image_both_versions(self):
        for p, _, raw in self.samples:
            f = self.write("raw.bin", raw)
            self.assertEqual(prep.preparar(f, self.base, log=self.log).read_bytes(), raw)

    def test_existing_identical(self):
        p, _, raw = self.samples[0]
        out = self.write(p.recovery_name, raw)
        self.assertEqual(prep.preparar(out, self.base, log=self.log), out)

    def test_no_overwrite(self):
        p, _, raw = self.samples[0]
        out = self.write(p.recovery_name, b"preserve")
        f = self.write("raw.bin", raw)
        with self.assertRaises(FileExistsError):
            prep.preparar(f, self.base, log=self.log)
        self.assertEqual(out.read_bytes(), b"preserve")

    def test_no_overwrite_original(self):
        p, original, _ = self.samples[0]
        f = self.write(p.original_name, original)
        with self.assertRaises(FileExistsError):
            prep.preparar(f, self.base, saida=f, log=self.log)
        self.assertEqual(f.read_bytes(), original)

    def test_modified_image(self):
        for p, _, raw in self.samples:
            f = self.write("modified.bin", raw[:-1]+bytes([raw[-1]^1]))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prep.preparar(f, self.base, log=self.log)
            self.assertFalse((self.base/p.recovery_name).exists())

    def test_modified_wrapper(self):
        for p, orig, _ in self.samples:
            f = self.write("modified.bin", orig[:80]+bytes([orig[80]^1])+orig[81:])
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prep.preparar(f, self.base, log=self.log)

    def test_empty_path(self):
        with self.assertRaises(ValueError):
            prep.preparar("", self.base, log=self.log)

    def test_wrong_size_and_format(self):
        with self.assertRaises(ValueError):
            prep.preparar(self.write("bad.bin", b"x"), self.base, log=self.log)
        _, original, _ = self.samples[0]
        with self.assertRaisesRegex(ValueError, "Cabeçalho"):
            prep.preparar(self.write("bad.bin", b"xxxx"+original[4:]), self.base, log=self.log)

    def test_checksums_even_if_hash_matches(self):
        p, _, raw = self.samples[0]
        for offset in (16, len(raw)-1):
            data = raw[:offset]+bytes([raw[offset]^1])+raw[offset+1:]
            modified = replace(p, image_sha256=fw.sha256(data))
            with self.assertRaisesRegex(ValueError, "Checksum"):
                fw.validate_image(data, modified)

    def test_header_even_if_hash_matches(self):
        p, _, raw = self.samples[0]
        data = b"xxxx"+raw[4:]
        with self.assertRaisesRegex(ValueError, "kernel"):
            fw.validate_image(data, replace(p, image_sha256=fw.sha256(data)))

    def test_detection_ignores_filename(self):
        for p, original, raw in self.samples:
            f = self.write("arbitrario.bin", original)
            result = fw.load_firmware(f)
            self.assertTrue(result.wrapped)
            self.assertEqual(result.profile, p)
            self.assertEqual(result.image, raw)

    def test_custom_output(self):
        _, _, raw = self.samples[1]
        f = self.write("raw.bin", raw)
        out = prep.preparar(f, self.base, saida="custom.bin", log=self.log)
        self.assertEqual(out, self.base/"custom.bin")
        self.assertEqual(out.read_bytes(), raw)


    def test_same_size_different_profile(self):
        p, original, raw = self.samples[0]
        alternate, original2, raw2 = synthetic(fw.PROFILES[1], 4, 8, 100)
        # Troca conteúdo do kernel, com checksum 0, mas tamanho igual.
        modified = raw2[:16] + bytes.fromhex("0001ffff") + raw2[20:]
        original2 = original2[:100] + modified
        alternate = replace(alternate, image_sha256=fw.sha256(modified),
                            original_sha256=fw.sha256(original2))
        with patch.object(fw, "PROFILES", (p, alternate)):
            self.assertEqual(fw.identify(original2).profile, alternate)
            self.assertEqual(fw.identify(modified).profile, alternate)

    def test_ambiguous_identity_rejected(self):
        p, _, raw = self.samples[0]
        with patch.object(fw, "PROFILES", (p, replace(p, version="other"))):
            with self.assertRaisesRegex(ValueError, "ambígua"):
                fw.identify(raw)

    def test_read_bounded_existing_image(self):
        p, _, raw = self.samples[0]
        f = self.write("large.bin", raw+b"x")
        self.assertFalse(fw.matches_image(f, p))
        f.write_bytes(raw)
        self.assertTrue(fw.matches_image(f, p))

    def test_resolve_path_fallback_and_quotes(self):
        other = self.base/"other"
        other.mkdir()
        actual = self.write("firmware.bin", b"x")
        self.assertEqual(fw.resolve_path('"firmware.bin"', other, fallback=self.base), actual)
        self.assertEqual(fw.resolve_path(actual, other), actual)


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.base = Path(self.dir.name)
        self.samples = [synthetic(fw.PROFILES[0],4,8,100),
                        synthetic(fw.PROFILES[1],10,14,120)]
        for obj, key, value in ((menu,"BASE",self.base),
                                (fw,"PROFILES",tuple(x[0] for x in self.samples)),
                                (menu,"PROFILES",tuple(x[0] for x in self.samples))):
            mock = patch.object(obj,key,value)
            mock.start()
            self.addCleanup(mock.stop)

    def write(self, idx):
        p, _, raw = self.samples[idx]
        (self.base/p.recovery_name).write_bytes(raw)
        return p.recovery_name

    def test_routing(self):
        filename = self.write(0)
        with patch("builtins.input",side_effect=["1","2","3","4","5","x","0"]), \
             patch.object(menu.subprocess,"run",return_value=subprocess.CompletedProcess([],0)) as run, \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(menu.main(),0)
            self.assertEqual([c.args[0][1:] for c in run.call_args_list],[
                ["preparar-firmware.py"],
                ["recuperador-w6-1500.py","--diagnostico"],
                ["recuperador-w6-1500.py",filename],
                ["recuperador-w6-1500.py","--autoteste"],
            ])
            self.assertIn("LAN 1",output.getvalue())

    def test_missing_firmware(self):
        with patch("builtins.input",side_effect=["3","0"]), \
             patch.object(menu.subprocess,"run") as run, redirect_stdout(io.StringIO()):
            self.assertEqual(menu.main(),0)
            run.assert_not_called()

    def test_new_only(self):
        filename=self.write(1)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(menu.selecionar_firmware().name,filename)

    def test_two_versions_require_choice(self):
        self.write(0)
        filename=self.write(1)
        with patch("builtins.input",return_value="2"), redirect_stdout(io.StringIO()):
            self.assertEqual(menu.selecionar_firmware().name,filename)

    def test_cancel_two_versions(self):
        self.write(0); self.write(1)
        with patch("builtins.input",return_value="0"), redirect_stdout(io.StringIO()):
            self.assertIsNone(menu.selecionar_firmware())

    def test_invalid_candidate(self):
        p, _, _ = self.samples[0]
        (self.base/p.recovery_name).write_bytes(b"invalid")
        filename = self.write(1)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(menu.selecionar_firmware().name,filename)


if __name__ == "__main__":
    unittest.main(verbosity=2)
