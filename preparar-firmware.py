#!/usr/bin/env python3
"""Prepara offline as duas imagens de recuperação W6-1500 conhecidas."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from firmware_w61500 import VERSION, PROFILES, load_firmware, report, sha256

BASE = Path(__file__).resolve().parent


def resolver(caminho, base=BASE):
    texto = str(caminho).strip().strip('"')
    if not texto:
        raise ValueError("Nenhum caminho informado.")
    path = Path(texto).expanduser()
    return (Path(base) / path).resolve() if not path.is_absolute() else path.resolve()


def preparar(caminho, base=BASE, *, saida=None, log=print):
    """Mantém saída padrão na pasta da ferramenta, sem sobrescrever arquivos."""
    base = Path(base).resolve()
    origem = resolver(caminho, base)
    validado = load_firmware(origem)
    profile, image = validado.profile, validado.image
    destino = resolver(saida, base) if saida is not None else base / profile.recovery_name
    report(validado, log)
    if destino.is_file():
        if destino.stat().st_size == profile.image_size and sha256(destino.read_bytes()) == profile.image_sha256:
            log("Arquivo de recuperação idêntico já existente; preservado.")
            return destino
        raise FileExistsError(f"Já existe um arquivo diferente: {destino}. Nenhum arquivo foi sobrescrito.")
    criado = False
    try:
        with destino.open("xb") as arquivo:
            criado = True
            if arquivo.write(image) != len(image):
                raise OSError("Gravação incompleta.")
        if destino.stat().st_size != profile.image_size or sha256(destino.read_bytes()) != profile.image_sha256:
            raise OSError("Falha na verificação do arquivo gravado.")
    except (OSError, KeyboardInterrupt):
        if criado:
            try:
                destino.unlink()
            except OSError as exc:
                log(f"Aviso: não foi possível remover a saída incompleta: {exc}")
        raise
    log("Imagem de recuperação criada e verificada.")
    return destino


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", nargs="?", help="Arquivo oficial ou imagem preparada.")
    parser.add_argument("-o", "--saida", help="Caminho de saída opcional (não sobrescreve).")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    print(f"PREPARADOR DE FIRMWARE W6-1500 | v{VERSION}")
    print("Detecção automática de 1.25.4.175659 e 1.33.19.377637.")
    print("Preparação offline. Nenhum dado será enviado ao roteador.")
    try:
        if args.firmware is None:
            print("\nExemplos de arquivos na mesma pasta da ferramenta:")
            for p in PROFILES:
                print(f"  {BASE / p.original_name}")
            print("\nSe estiverem nessa pasta, basta informar o nome do arquivo.")
            caminho = input("Caminho do firmware: ")
            origem = resolver(caminho, BASE)
        else:
            origem = resolver(args.firmware, Path.cwd())
        saida = resolver(args.saida, Path.cwd()) if args.saida else None
        destino = preparar(origem, BASE, saida=saida)
        print(f"\nArquivo: {destino}")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.")
        return 130
    except (OSError, ValueError) as erro:
        print(f"\nERRO: {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
