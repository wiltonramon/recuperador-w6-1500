#!/usr/bin/env python3
"""Prepara exclusivamente a imagem de recuperação W6-1500 1.25.4 validada."""
from pathlib import Path
import hashlib
import sys

SIZE = 10431528
OFFSET = 37322
SHA256 = "D8FE808EFD5B5F3B6877D7D92B0D9C11A2EBC4A1D7B0591C73A8015AD5AE2F16"
BASE = Path(__file__).resolve().parent
FIRMWARE_EXEMPLO = "w6-1500-1.25.4.175659.bin"


def preparar(caminho, base=BASE):
    base = Path(base).resolve()
    caminho = str(caminho).strip().strip('"')
    if not caminho:
        raise ValueError("Nenhum arquivo informado.")
    origem = Path(caminho).expanduser()
    if not origem.is_absolute():
        origem = base / origem
    if not origem.is_file():
        raise ValueError(f"Arquivo não localizado: {origem}")
    if origem.stat().st_size not in (SIZE, SIZE + OFFSET):
        raise ValueError("Tamanho de firmware não reconhecido.")
    dados = origem.read_bytes()
    if len(dados) == SIZE:
        imagem = dados
    elif len(dados) == SIZE + OFFSET and dados[:4] == b"itbs":
        imagem = dados[OFFSET:]
    else:
        raise ValueError("Formato de firmware não reconhecido.")
    if len(imagem) != SIZE or hashlib.sha256(imagem).hexdigest().upper() != SHA256:
        raise ValueError("Firmware incompatível ou alterado.")
    saida = base / "W61500.bin"
    if saida.exists():
        if not saida.is_file() or saida.stat().st_size != SIZE or saida.read_bytes() != imagem:
            raise FileExistsError(
                "Já existe um W61500.bin diferente. Nenhum arquivo foi sobrescrito."
            )
    else:
        with saida.open("xb") as arquivo:
            arquivo.write(imagem)
    return saida


def main():
    print("PREPARADOR DE FIRMWARE W6-1500")
    print("Aceita somente a imagem de recuperação 1.25.4 validada.")
    print("\nExemplo de caminho (firmware na mesma pasta da ferramenta):")
    print(BASE / FIRMWARE_EXEMPLO)
    print("\nSe estiver nessa pasta, basta informar o nome:")
    print(FIRMWARE_EXEMPLO)
    print("Também aceita o W61500.bin oficial de recuperação.")
    try:
        caminho = input("\nCaminho do firmware oficial: ")
        saida = preparar(caminho)
        print("\nFirmware preparado e validado com sucesso.")
        print(f"Arquivo: {saida}")
        print(f"SHA-256: {SHA256}")
        return 0
    except KeyboardInterrupt:
        print("\nCancelado.")
        return 130
    except (OSError, ValueError) as erro:
        print(f"\nERRO: {erro}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
