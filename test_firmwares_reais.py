"""Testes de integração com os dois firmwares fornecidos pelo usuário.

Uso: py -3 test_firmwares_reais.py <original-1.25.4> <original-1.33.19>
Todos os datagramas são locais (127.0.0.1). Nenhum roteador é acessado.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from firmware_w61500 import PROFILES, load_firmware, sha256
from test_support import full_transfer, load_script
from tftp_loopback import require

BASE = Path(__file__).resolve().parent
prep = load_script("preparar-firmware.py", "preparador")
m = load_script("recuperador-w6-1500.py", "recuperador")


def run(paths, official=None):
    with tempfile.TemporaryDirectory() as d:
        directory = Path(d)
        for profile, original in zip(PROFILES, paths, strict=True):
            result = load_firmware(original)
            require(result.profile == profile and result.wrapped, 'Verificação de integração: result.profile == profile and result.wrapped')
            require(sha256(original.read_bytes()) == profile.original_sha256, 'Verificação de integração: sha256(original.read_bytes()) == profile.original_sha256')
            image = prep.preparar(original, directory)
            require(image.name == profile.recovery_name, 'Verificação de integração: image.name == profile.recovery_name')
            require(image.read_bytes() == result.image, 'Verificação de integração: image.read_bytes() == result.image')
            require(m.validate(original) == m.validate(image) == result.image, 'Verificação de integração: m.validate(original) == m.validate(image) == result.image')
            require(prep.preparar(image, directory) == image, 'Verificação de integração: prep.preparar(image, directory) == image')
            require(prep.preparar(original, directory) == image, 'Verificação de integração: prep.preparar(original, directory) == image')
            if official and profile == PROFILES[0]:
                require(official.read_bytes() == image.read_bytes(), 'Verificação de integração: official.read_bytes() == image.read_bytes()')
                print("OK imagem 1.25.4 idêntica à fornecida pelo suporte.")
            # Teste da interface CLI em modo offline.
            for path in (original, image):
                result_cli = subprocess.run(
                    [sys.executable, str(BASE/"recuperador-w6-1500.py"),
                     str(path), "--validar"], cwd=directory, check=True,
                    capture_output=True, encoding="utf-8", errors="replace",
                    env=os.environ | {"PYTHONUTF8":"1"}
                )
                require(profile.version in result_cli.stdout, 'Verificação de integração: profile.version in result_cli.stdout')
                require("Validação offline concluída" in result_cli.stdout, 'Verificação de integração: "Validação offline concluída" in result_cli.stdout')
            full_transfer(m, image)
        require(len(list(directory.glob("*.bin"))) == 2, 'Verificação de integração: len(list(directory.glob("*.bin"))) == 2')
        print("OK coexistência das duas imagens. Testes reais de arquivo aprovados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_antigo", type=Path)
    parser.add_argument("original_novo", type=Path)
    parser.add_argument("--recuperacao-antiga", type=Path)
    args = parser.parse_args()
    run([args.original_antigo, args.original_novo], args.recuperacao_antiga)
