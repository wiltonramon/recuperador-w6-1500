"""Funções compartilhadas pelas suítes de teste (não usadas na recuperação)."""
import importlib.util
from pathlib import Path
from tftp_loopback import simulate_upload

BASE = Path(__file__).resolve().parent


def load_script(filename, name):
    spec = importlib.util.spec_from_file_location(name, BASE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def full_transfer(core, path):
    data = core.validate(Path(path), lambda _: None)
    result = simulate_upload(core.Tftp, data)
    print(f"OK transferência integral simulada: {result.size:,} bytes, "
          f"{result.blocks:,} blocos, SHA-256 {result.digest.upper()}.")
