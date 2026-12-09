#!/usr/bin/env python3
"""Prepara offline as duas imagens de recuperação W6-1500 conhecidas."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from firmware_w61500 import (
    VERSION, load_firmware, matches_image, report, resolve_path,
    show_examples, supported_versions,
)

BASE = Path(__file__).resolve().parent


def preparar(caminho, base=BASE, *, saida=None, log=print):
    """Mantém saída padrão na pasta da ferramenta, sem sobrescrever arquivos."""
    base = Path(base).resolve()
    origem = resolve_path(caminho, base)
    validado = load_firmware(origem)
    profile, image = validado.profile, validado.image
    destino = resolve_path(saida, base) if saida is not None else base / profile.recovery_name
    report(validado, log)
    if destino.is_file():
        if matches_image(destino, profile):
            log("Arquivo de recuperação idêntico já existente; preservado.")
            return destino
        raise FileExistsError(f"Já existe um arquivo diferente: {destino}. Nenhum arquivo foi sobrescrito.")
    criado = False
    try:
        with destino.open("xb") as arquivo:
            criado = True
            if arquivo.write(image) != len(image):
                raise OSError("Gravação incompleta.")
        if not matches_image(destino, profile):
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
    print(f"Detecção automática de {supported_versions()}.")
    print("Preparação offline. Nenhum dado será enviado ao roteador.")
    try:
        if args.firmware is None:
            print()
            show_examples(BASE)
            print("\nSe estiverem nessa pasta, basta informar o nome do arquivo.")
            caminho = input("Caminho do firmware: ")
            origem = resolve_path(caminho, BASE)
        else:
            origem = resolve_path(args.firmware, Path.cwd())
        saida = resolve_path(args.saida, Path.cwd()) if args.saida else None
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
