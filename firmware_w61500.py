"""Perfis e validação compartilhados pelo preparador e recuperador W6-1500."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import struct

VERSION = "1.3.1"
HEADER = struct.Struct(">4sIII")


@dataclass(frozen=True)
class FirmwareProfile:
    version: str
    original_name: str
    recovery_name: str
    original_size: int
    offset: int
    image_size: int
    original_sha256: str
    image_sha256: str
    kernel_size: int
    rootfs_size: int


PROFILES = (
    FirmwareProfile(
        "1.25.4.175659", "w6-1500-1.25.4.175659.bin", "W61500.bin",
        10_468_850, 37_322, 10_431_528,
        "B489E5568E7C9E06ADADDAA4CD947D0F5F726763F466D06D19E3EFDAFDE7284D",
        "D8FE808EFD5B5F3B6877D7D92B0D9C11A2EBC4A1D7B0591C73A8015AD5AE2F16",
        1_997_828, 8_433_668,
    ),
    FirmwareProfile(
        "1.33.19.377637", "W6-1500-1.33.19.377637.bin", "W61500-1.33.19.bin",
        10_748_286, 47_446, 10_700_840,
        "3BDE018DED327CDF751627C069AB41CDB59CA5E9B9DCACA7B60867D90CEC1E89",
        "EA2EDFF5984D10CF4EF9FC12E3928B2D6731548A6A47DF500F58A04A760ACE38",
        2_000_900, 8_699_908,
    ),
)


@dataclass(frozen=True)
class ValidatedFirmware:
    profile: FirmwareProfile
    image: bytes
    wrapped: bool


def sha256(data):
    return hashlib.sha256(data).hexdigest().upper()


def checksum16(data):
    if len(data) % 2:
        raise ValueError("Bloco Realtek com tamanho ímpar.")
    return sum(n for (n,) in struct.iter_unpack(">H", data)) & 0xffff


def validate_image(data: bytes, profile: FirmwareProfile) -> None:
    """Aceita somente a imagem exata conhecida, com todas as validações."""
    if len(data) != profile.image_size:
        raise ValueError("Tamanho da imagem de recuperação inválido.")
    if sha256(data) != profile.image_sha256:
        raise ValueError("SHA-256 da imagem incompatível ou alterado.")
    kernel = HEADER.unpack_from(data)
    if kernel != (b"cr6c", 0x80a00000, 0x900000, profile.kernel_size):
        raise ValueError("Cabeçalho do kernel inválido.")
    root = HEADER.size + kernel[3]
    if root + HEADER.size > len(data):
        raise ValueError("RootFS fora dos limites da imagem.")
    rootfs = HEADER.unpack_from(data, root)
    if rootfs != (b"r6cr", 0x2d0000, 0xe00000, profile.rootfs_size):
        raise ValueError("Cabeçalho do RootFS inválido.")
    start = root + HEADER.size
    if start + rootfs[3] != len(data) or data[start:start+4] != b"hsqs":
        raise ValueError("Limites ou assinatura SquashFS do RootFS inválidos.")
    view = memoryview(data)
    if checksum16(view[HEADER.size:root]) or checksum16(view[start:]):
        raise ValueError("Checksum Realtek inválido.")


def supported_versions():
    return " e ".join(profile.version for profile in PROFILES)


def show_examples(base: Path, *, include_recovery=False, log=print):
    log("Exemplos de arquivos na mesma pasta da ferramenta:")
    for profile in PROFILES:
        log(f"  {base / profile.original_name}")
        if include_recovery:
            log(f"  {base / profile.recovery_name}")


def resolve_path(value, base: Path, *, fallback=None) -> Path:
    text = str(value).strip().strip('"')
    if not text:
        raise ValueError("Nenhum caminho informado.")
    path = Path(text).expanduser()
    if path.is_absolute():
        return path.resolve()
    result = (Path(base) / path).resolve()
    if fallback is not None and not result.is_file():
        return (Path(fallback) / path).resolve()
    return result


def _validate_wrapper(data, profile):
    version = profile.version.rsplit(".", 1)[0].encode("ascii")
    if (data[:4] != b"itbs" or data[6:6+len(version)+1] != version + bytes(1)
            or data[70:77] != b"W6-1500"):
        raise ValueError("Cabeçalho Intelbras incompatível.")
    if sha256(data) != profile.original_sha256:
        raise ValueError("SHA-256 do firmware original incompatível ou alterado.")
    image = data[profile.offset:]
    validate_image(image, profile)
    return image


def identify(data: bytes) -> ValidatedFirmware:
    """Reconhece o conteúdo exato, inclusive se perfis futuros compartilharem tamanho."""
    matches = []
    failures = []
    size = len(data)
    for profile in PROFILES:
        for wrapped, expected_size in ((True, profile.original_size),
                                       (False, profile.image_size)):
            if size != expected_size:
                continue
            try:
                if wrapped:
                    image = _validate_wrapper(data, profile)
                else:
                    validate_image(data, profile)
                    image = data
                matches.append(ValidatedFirmware(profile, image, wrapped))
            except ValueError as exc:
                failures.append(exc)
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError("Firmware corresponde a mais de um perfil; identificação ambígua.")
    if failures:
        raise failures[0]
    raise ValueError("Tamanho de firmware não reconhecido. Use uma das versões suportadas.")


def load_firmware(path: Path) -> ValidatedFirmware:
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Arquivo de firmware não localizado: {path}")
    sizes = {size for p in PROFILES for size in (p.original_size, p.image_size)}
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size not in sizes:
            raise ValueError("Tamanho de firmware não reconhecido.")
        data = stream.read(max(sizes)+1)
    return identify(data)


def matches_image(path: Path, profile: FirmwareProfile) -> bool:
    """Verificação limitada ao tamanho esperado, sem carregar arquivos arbitrários."""
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != profile.image_size:
            return False
        data = stream.read(profile.image_size + 1)
    return len(data) == profile.image_size and sha256(data) == profile.image_sha256


def report(result: ValidatedFirmware, log=print):
    p = result.profile
    log(f"Firmware {p.version} validado: {len(result.image):,} bytes.")
    if result.wrapped:
        log(f"SHA-256 original: {p.original_sha256}")
        log(f"Encapsulamento Intelbras removido: {p.offset:,} bytes (em memória).")
    else:
        log("Imagem de recuperação Realtek já preparada.")
    log(f"SHA-256: {p.image_sha256}")
    log("Checksums kernel e RootFS: 0x0000.")
