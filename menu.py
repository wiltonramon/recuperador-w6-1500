#!/usr/bin/env python3
"""Menu de distribuição do recuperador W6-1500."""
from pathlib import Path
import os
import subprocess
import sys

BASE = Path(__file__).resolve().parent
CORE = "recuperador-w6-1500.py"

def main():
    if sys.version_info < (3, 12):
        print("Instale o Python 3.12 ou superior.")
        return 1
    print("RECUPERADOR W6-1500 | v1.2.0")
    print("Ferramenta independente, não oficial.")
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
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrado.")
            return 0
        if escolha == "0":
            return 0
        elif escolha == "1":
            args = ["preparar-firmware.py"]
        elif escolha == "2":
            args = [CORE, "--diagnostico"]
        elif escolha == "3":
            if not (BASE / "W61500.bin").is_file():
                print("Prepare o firmware pela opção 1 primeiro.")
                continue
            args = [CORE, "W61500.bin"]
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
        try:
            result = subprocess.run([sys.executable, *args], cwd=BASE)
            if result.returncode:
                print("Operação não concluída. Confira os avisos acima.")
                print("Se houve envio de firmware, mantenha a fonte ligada.")
        except OSError as exc:
            print(f"Falha ao executar: {exc}")

if __name__ == "__main__":
    sys.exit(main())
