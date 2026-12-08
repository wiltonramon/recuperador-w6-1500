"""Testes de integração com os dois firmwares fornecidos pelo usuário.

Uso: py -3 test_firmwares_reais.py <original-1.25.4> <original-1.33.19>
Todos os datagramas são locais (127.0.0.1). Nenhum roteador é acessado.
"""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from firmware_w61500 import PROFILES, load_firmware, sha256
from test_recuperador import full_transfer, m

BASE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("preparador", BASE / "preparar-firmware.py")
prep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prep)


def run(paths, official=None):
    with tempfile.TemporaryDirectory() as d:
        directory = Path(d)
        for profile, original in zip(PROFILES, paths, strict=True):
            result = load_firmware(original)
            assert result.profile == profile and result.wrapped
            assert sha256(original.read_bytes()) == profile.original_sha256
            image = prep.preparar(original, directory)
            assert image.name == profile.recovery_name
            assert image.read_bytes() == result.image
            assert m.validate(original) == m.validate(image) == result.image
            assert prep.preparar(image, directory) == image
            assert prep.preparar(original, directory) == image
            if official and profile == PROFILES[0]:
                assert official.read_bytes() == image.read_bytes()
                print("OK imagem 1.25.4 idêntica à fornecida pelo suporte.")
            # Teste da interface CLI em modo offline.
            for path in (original, image):
                result_cli = subprocess.run(
                    [sys.executable, str(BASE/"recuperador-w6-1500.py"),
                     str(path), "--validar"], cwd=directory, check=True,
                    capture_output=True, encoding="utf-8", errors="replace",
                    env=__import__("os").environ | {"PYTHONUTF8":"1"}
                )
                assert profile.version in result_cli.stdout
                assert "Validação offline concluída" in result_cli.stdout
            full_transfer(image)
        assert len(list(directory.glob("*.bin"))) == 2
        print("OK coexistência das duas imagens. Testes reais de arquivo aprovados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_antigo", type=Path)
    parser.add_argument("original_novo", type=Path)
    parser.add_argument("--recuperacao-antiga", type=Path)
    args = parser.parse_args()
    run([args.original_antigo, args.original_novo], args.recuperacao_antiga)
