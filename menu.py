#!/usr/bin/env python3
"""Menu de distribuição do recuperador W6-1500."""
from pathlib import Path
import os
import subprocess
import sys
from firmware_w61500 import VERSION, PROFILES, load_firmware, supported_versions

BASE = Path(__file__).resolve().parent
CORE = "recuperador-w6-1500.py"


def selecionar_firmware():
    """Mostra as versões reais, independentemente de seus nomes."""
    candidatos = []
    for p in PROFILES:
        arquivo = BASE / p.recovery_name
        if arquivo.is_file():
            try:
                resultado = load_firmware(arquivo)
                candidatos.append((arquivo, resultado.profile.version))
            except (OSError, ValueError) as exc:
                print(f"Ignorado {arquivo.name}: {exc}")
    if not candidatos:
        print("Prepare o firmware pela opção 1 primeiro.")
        return None
    if len(candidatos) == 1:
        arquivo, versao = candidatos[0]
        print(f"Imagem detectada: {versao} ({arquivo.name}).")
        return arquivo
    print("Imagens válidas disponíveis:")
    for i, (arquivo, versao) in enumerate(candidatos, 1):
        print(f"  {i} - {versao} ({arquivo.name})")
    print("  0 - Cancelar")
    escolha = input("Escolha a versão para recuperar: ").strip()
    if escolha in [str(i) for i in range(1, len(candidatos)+1)]:
        return candidatos[int(escolha)-1][0]
    print("Seleção cancelada.")
    return None


def main():
    if sys.version_info < (3, 12):
        print("Instale o Python 3.12 ou superior.")
        return 1
    print(f"RECUPERADOR W6-1500 | v{VERSION}")
    print("Ferramenta independente, não oficial.")
    print(f"Firmwares: {supported_versions()}.")
    print("Para recuperação: conecte o PC diretamente à porta LAN 1.")
    print("Execute o inicializador como administrador.")
    while True:
        print("\n1 - Preparar firmware")
        print("2 - Diagnosticar conexão (sem gravar)")
        print("3 - Recuperar firmware")
        print("4 - Executar autoteste local")
        print("5 - Abrir manual em PDF")
        print("0 - Sair")
        try:
            escolha = input("\nOpção: ").strip()
            if escolha == "0":
                return 0
            elif escolha == "1":
                args = ["preparar-firmware.py"]
            elif escolha == "2":
                args = [CORE, "--diagnostico"]
            elif escolha == "3":
                firmware = selecionar_firmware()
                if firmware is None:
                    continue
                args = [CORE, firmware.name]
            elif escolha == "4":
                args = [CORE, "--autoteste"]
            elif escolha == "5":
                manual = BASE / "Manual-de-Recuperacao-W6-1500.pdf"
                if os.name == "nt" and manual.is_file():
                    try:
                        os.startfile(str(manual))
                    except OSError as exc:
                        print(f"Não foi possível abrir o manual: {exc}")
                        print(manual)
                else:
                    print(f"Abra o manual: {manual}")
                continue
            else:
                print("Opção inválida.")
                continue
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrado.")
            return 0
        try:
            result = subprocess.run([sys.executable, *args], cwd=BASE)
            if result.returncode:
                print("Operação não concluída. Confira os avisos acima.")
                print("Se houve envio de firmware, mantenha a fonte ligada.")
        except KeyboardInterrupt:
            print("\nOperação interrompida. Se houve envio, mantenha a fonte ligada.")
            return 130
        except OSError as exc:
            print(f"Falha ao executar: {exc}")


if __name__ == "__main__":
    sys.exit(main())
