#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recuperador independente Intelbras W6-1500. Python 3.12+.
Somente a imagem oficial de recuperação 1.25.4 comprovada pelo SHA-256.
Não contém firmware. Não é um programa oficial da Intelbras.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import uuid

VERSION = "1.2.0"
ROUTER = "192.168.1.6"
LOCAL = "192.168.1.2"
PORT = 69
FILENAME = "firmware.bin"
SIZE = 10431528
SHA256 = "D8FE808EFD5B5F3B6877D7D92B0D9C11A2EBC4A1D7B0591C73A8015AD5AE2F16"
WRQ = b"\x00\x02firmware.bin\x00octet\x00"
BLOCK_SIZE = 512
TIMEOUT = 5.0
RETRIES = 3


class TftpError(Exception):
    pass


class Journal:
    def __init__(self, path: Path):
        self.path = path
        try:
            self.file = path.open("x", encoding="utf-8")
        except OSError:
            self.file = None
            print("Aviso: não foi possível criar o arquivo de log.")

    def __call__(self, message: str):
        line = f"[{datetime.now():%H:%M:%S}] {message}"
        print(line, flush=True)
        if self.file is not None:
            self.file.write(line + "\n")
            self.file.flush()

    def close(self):
        if self.file is not None:
            self.file.close()


def checksum16(data):
    if len(data) % 2:
        raise ValueError("Bloco Realtek com tamanho ímpar.")
    return sum(n for (n,) in struct.iter_unpack(">H", data)) & 0xffff


def validate(path: Path, log=print) -> bytes:
    if not path.is_file():
        raise ValueError("Arquivo de firmware não localizado.")
    if path.stat().st_size != SIZE:
        raise ValueError(f"Tamanho inesperado. Esperado: {SIZE} bytes.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != SHA256:
        raise ValueError("SHA-256 não corresponde ao W61500.bin oficial 1.25.4.")
    ksig, kload, kburn, klen = struct.unpack_from(">4sIII", data)
    root = 16 + klen
    if (ksig, kload, kburn, klen, root) != (
        b"cr6c", 0x80a00000, 0x900000, 1997828, 1997844
    ):
        raise ValueError("Cabeçalho do kernel inválido.")
    rsig, rload, rburn, rlen = struct.unpack_from(">4sIII", data, root)
    if (rsig, rload, rburn, rlen) != (b"r6cr", 0x2d0000, 0xe00000, 8433668):
        raise ValueError("Cabeçalho do RootFS inválido.")
    if root + 16 + rlen != len(data) or data[root + 16:root + 20] != b"hsqs":
        raise ValueError("Limites do RootFS inválidos.")
    if checksum16(memoryview(data)[16:root]) or checksum16(memoryview(data)[root+16:]):
        raise ValueError("Checksum Realtek inválido.")
    log(f"Firmware oficial 1.25.4 validado: {len(data):,} bytes.")
    log(f"SHA-256: {SHA256}")
    log("Checksums kernel e RootFS: 0x0000.")
    return data


class Tftp:
    """Cliente TFTP (RFC 1350) com tolerância a ACKs preenchidos."""
    def __init__(self, host=ROUTER, port=PORT, local=None, timeout=TIMEOUT,
                 retries=RETRIES, log=print, verbose=False):
        self.target = (host, port)
        self.local = local
        self.timeout = timeout
        self.retries = retries
        self.log = log
        self.verbose = verbose
        self.sock = None
        self.peer = None
        self.padded_warned = False

    def __enter__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Sem vínculo explícito ao IP local quando não solicitado.
            if self.local:
                self.sock.bind((self.local, 0))
        except BaseException:
            self.sock.close()
            raise
        return self

    def __exit__(self, *_):
        self.sock.close()

    def exchange(self, packet, endpoint, want, first=False):
        for attempt in range(1, self.retries + 1):
            self.sock.sendto(packet, endpoint)
            if first:
                self.log(f"WRQ tentativa {attempt}/{self.retries}; socket {self.sock.getsockname()}; destino {endpoint}.")
                self.log(f"WRQ hex: {packet.hex(' ')}")
            deadline = time.monotonic() + self.timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.sock.settimeout(remaining)
                try:
                    data, sender = self.sock.recvfrom(65535)
                except socket.timeout:
                    break
                if first or self.verbose:
                    self.log(f"RX {sender[0]}:{sender[1]} ({len(data)} B): {data[:64].hex(' ')}")
                if sender[0] != self.target[0] or (not first and sender != endpoint):
                    if first or self.verbose:
                        self.log("Datagrama ignorado: origem diferente.")
                    continue
                if len(data) < 4:
                    if first or self.verbose:
                        self.log("Datagrama ignorado: cabeçalho curto.")
                    continue
                opcode, block = struct.unpack_from(">HH", data)
                if opcode == 5:
                    msg = data[4:].split(b"\0", 1)[0].decode("ascii", "replace")
                    raise TftpError(f"Servidor respondeu TFTP ERROR {block}: {msg}")
                if opcode == 6:
                    raise TftpError("Servidor ofereceu opções não solicitadas.")
                if opcode == 4 and block == want:
                    # Aceita o cabeçalho ACK mesmo quando há bytes adicionais.
                    if len(data) > 4 and not self.padded_warned:
                        self.log(f"ACK com {len(data)} bytes: aceito cabeçalho de 4 bytes.")
                        self.padded_warned = True
                    return sender
                if first or self.verbose:
                    self.log(f"Datagrama ignorado: opcode={opcode}, bloco={block}.")
            self.log(f"Sem ACK {want}; tentativa {attempt}/{self.retries}.")
        raise TftpError(f"Sem resposta válida para ACK {want}.")

    def handshake(self):
        self.peer = self.exchange(WRQ, self.target, 0, first=True)
        self.log(f"ACK 0 confirmado; servidor TFTP na porta {self.peer[1]}.")

    def diagnostic(self):
        """WRQ somente; não envia nenhum bloco DATA."""
        self.handshake()
        try:
            self.sock.sendto(b"\x00\x05\x00\x00Diagnostic only\x00", self.peer)
        except OSError as exc:
            self.log(f"Aviso ao encerrar sessão de diagnóstico: {exc}")
        self.log("Diagnóstico bem-sucedido. Nenhum bloco do firmware foi enviado.")

    def upload(self, data: bytes):
        if not data or len(data) // BLOCK_SIZE >= 65535:
            raise ValueError("Tamanho de transferência inválido.")
        self.handshake()
        offset = 0
        block = 1
        last_pct = -1
        last_report = 0.0
        self.log("Iniciando envio dos blocos de dados. NÃO desligue a fonte.")
        while True:
            chunk = data[offset:offset+BLOCK_SIZE]
            self.exchange(struct.pack(">HH", 3, block) + chunk, self.peer, block)
            offset += len(chunk)
            pct = int(offset * 100 / len(data))
            now = time.monotonic()
            final = len(chunk) < BLOCK_SIZE
            if final or (pct != last_pct and pct < 100 and now-last_report >= .5):
                self.log(f"Enviado: {pct}% ({offset:,}/{len(data):,} bytes); ACK {block}.")
                last_report, last_pct = now, pct
            if final:
                break
            block += 1
        self.log("Último ACK recebido. A transferência terminou; a gravação na flash ainda não foi confirmada.")
        return offset


def ps(command: str) -> str:
    prefix = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-Command", prefix + command],
                            capture_output=True, encoding="utf-8",
                            errors="replace", timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Falha no PowerShell.")
    return result.stdout.strip()


def ps_rows(command: str) -> list:
    out = ps(command + " | ConvertTo-Json -Compress")
    if not out:
        return []
    obj = json.loads(out)
    return obj if isinstance(obj, list) else [obj]


def netsh(args, log):
    cmd = ["netsh", "interface", "ipv4", *args]
    log("Executando: " + " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True,
                            errors="replace", timeout=45)
    if result.stdout.strip():
        log(result.stdout.strip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"netsh retornou {result.returncode}.")


def choose_adapter(requested=None):
    rows = ps_rows("Get-NetAdapter -Physical | Select-Object ifIndex,Name,@{Name='Estado';Expression={$_.Status.ToString()}},LinkSpeed,InterfaceDescription")
    active = {int(row["ifIndex"]): row for row in rows if row["Estado"] == "Up"}
    if not active:
        raise RuntimeError("Nenhuma interface física com link.")
    for i, row in active.items():
        print(f"  {i}: {row['Name']} | {row['LinkSpeed']} | {row['InterfaceDescription']}")
    if requested is None:
        chosen = input("Índice da Ethernet ligada diretamente ao W6-1500: ").strip()
        if not chosen:
            raise KeyboardInterrupt
        requested = int(chosen)
    if requested not in active:
        raise ValueError("Interface inválida ou desconectada.")
    return requested


def get_dhcp(index):
    return ps(f"(Get-NetIPInterface -InterfaceIndex {index} -AddressFamily IPv4).Dhcp.ToString()") == "Enabled"


def has_ip(index):
    rows = ps_rows(f"Get-NetIPAddress -InterfaceIndex {index} -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object IPAddress,PrefixLength,@{{Name='Estado';Expression={{$_.AddressState.ToString()}}}}")
    return any(r["IPAddress"] == LOCAL and r["PrefixLength"] == 24
               and r["Estado"] == "Preferred" for r in rows)


def verify_route(index, log):
    for _ in range(12):
        if has_ip(index):
            break
        time.sleep(1)
    else:
        raise RuntimeError(f"{LOCAL}/24 não está pronto na interface escolhida.")
    rows = ps_rows(f"Find-NetRoute -RemoteIPAddress {ROUTER} | Select-Object InterfaceIndex,IPAddress,DestinationPrefix")
    if not rows or any(int(r["InterfaceIndex"]) != index for r in rows):
        raise RuntimeError("A rota para o bootloader está em outra interface. Desative redes concorrentes.")
    ips = [r["IPAddress"] for r in rows if r.get("IPAddress")]
    if ips and LOCAL not in ips:
        raise RuntimeError(f"Windows escolheu IP de origem inesperado: {ips}")
    log(f"Rota verificada: interface {index}, {LOCAL}/24.")


def neighbors(index):
    return ps_rows(f"Get-NetNeighbor -InterfaceIndex {index} -IPAddress {ROUTER} -ErrorAction SilentlyContinue | Select-Object IPAddress,LinkLayerAddress,@{{Name='Estado';Expression={{$_.State.ToString()}}}}")


def log_neighbors(index, log):
    try:
        rows = neighbors(index)
        log("ARP do Windows: " + (str(rows) if rows else "nenhuma entrada"))
    except Exception as exc:
        log(f"Não foi possível consultar a tabela ARP: {exc}")


def norm_mac(value):
    raw = value.replace(":", "").replace("-", "").upper()
    if not re.fullmatch(r"[0-9A-F]{12}", raw) or raw in ("000000000000", "FFFFFFFFFFFF"):
        raise ValueError("MAC inválido.")
    if int(raw[:2], 16) & 1:
        raise ValueError("MAC multicast não permitido.")
    return "-".join(raw[i:i+2] for i in range(0, 12, 2))


def prepare_static_neighbor(index, mac, log):
    mac = norm_mac(mac)
    rows = neighbors(index)
    for old in rows:
        if old["Estado"] == "Permanent":
            if old["LinkLayerAddress"].upper() == mac:
                log("Entrada ARP estática já existente; será preservada.")
                return False
            raise RuntimeError("Existe uma entrada ARP estática diferente. Não será modificada.")
    ps(f"Remove-NetNeighbor -InterfaceIndex {index} -IPAddress {ROUTER} -Confirm:$false -ErrorAction SilentlyContinue")
    netsh(["add", "neighbors", f"interface={index}", f"address={ROUTER}",
           f"neighbor={mac}", "store=active"], log)
    log("Entrada ARP estática temporária criada.")
    return True


def firewall_rule_name():
    return "W61500-" + uuid.uuid4().hex


def create_firewall_rule(index, name, log):
    """Autoriza somente os datagramas UDP de retorno do bootloader."""
    if not re.fullmatch(r"W61500-[0-9a-f]{32}", name):
        raise ValueError("Nome da regra temporária inválido.")
    # Resolve o alias pelo índice selecionado e já validado por verify_route.
    # Aspas simples duplicadas são o escape literal do PowerShell.
    program = "'" + sys.executable.replace("'", "''") + "'"
    log(f"Criando regra temporária do firewall: {name}.")
    ps(
        f"$nic = @(Get-NetIPInterface -InterfaceIndex {int(index)} -AddressFamily IPv4); "
        "if ($nic.Count -ne 1) { throw 'Interface IPv4 nao identificada' }; "
        "$iface = $nic[0].InterfaceAlias; "
        f"New-NetFirewallRule -Name '{name}' "
        "-DisplayName 'W6-1500 TFTP temporario' "
        "-Direction Inbound -Action Allow -Protocol UDP "
        f"-Program {program} -LocalAddress {LOCAL} -RemoteAddress {ROUTER} "
        "-InterfaceAlias $iface -Profile Any -ErrorAction Stop | Out-Null"
    )
    log("Regra temporária do firewall criada. O firewall permanece ativo.")


def remove_firewall_rule(name, log):
    if not re.fullmatch(r"W61500-[0-9a-f]{32}", name):
        raise ValueError("Nome da regra temporária inválido.")
    # Nunca remove outras regras, nem altera perfis ou o estado do firewall.
    ps(f"Remove-NetFirewallRule -Name '{name}' -ErrorAction Stop")
    log(f"Regra temporária do firewall removida: {name}.")


def run_windows(args, data, log):
    if os.name != "nt":
        raise RuntimeError("Diagnóstico/recuperação destinados ao Windows 10/11.")
    if (not args.manual or args.mac or not args.sem_regra_firewall) and not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError("Abra o PowerShell como administrador.")
    print("\nConecte o PC diretamente à porta LAN 1 do W6-1500. Desconecte os demais cabos de rede e desative o Wi-Fi.")
    index = choose_adapter(args.interface)
    dhcp = get_dhcp(index)
    change = not args.manual and dhcp
    if not change and not has_ip(index):
        raise RuntimeError(f"Configure manualmente {LOCAL}/24. Um IP estático diferente não será alterado.")
    if args.mac:
        mac = norm_mac(args.mac)
        print(f"ARP estático opcional: {ROUTER} -> {mac}. Confirme que esse MAC foi identificado no bootloader isolado.")
    if args.diagnostico:
        print("Diagnóstico: será enviado somente o pedido WRQ; nenhum bloco DATA do firmware será enviado.")
        word = "DIAGNOSTICAR"
    else:
        print("A gravação pode apagar configurações. Não desligue o equipamento durante a operação.")
        word = "RECUPERAR"
    if change:
        print("A configuração DHCP será alterada temporariamente e restaurada ao sair.")
    if not args.sem_regra_firewall:
        print("Uma regra temporária de entrada UDP, limitada ao Python, à Ethernet escolhida e aos IPs de recuperação, será criada e removida ao sair.")
    if input(f"Digite {word} para confirmar: ").strip() != word:
        log("Cancelado. Nenhuma alteração realizada.")
        return
    print("Se já estiver no modo de recuperação, não é necessário reiniciar agora.")
    print("Caso contrário, desligue a fonte, pressione RESET, ligue a fonte, aguarde 10 segundos após Power acender e solte RESET.")
    input("Pressione Enter quando estiver no modo de recuperação.")
    changed = False
    created_arp = False
    firewall_name = None
    try:
        if change:
            changed = True
            netsh(["set", "address", f"name={index}", "source=static",
                   f"address={LOCAL}", "mask=255.255.255.0",
                   "gateway=192.168.1.1", "store=active"], log)
        log("Aguardando 5 segundos para estabilização da conexão.")
        time.sleep(5)
        verify_route(index, log)
        log_neighbors(index, log)
        if args.mac:
            created_arp = prepare_static_neighbor(index, args.mac, log)
        if not args.sem_regra_firewall:
            # Guarde o nome antes da criação para tentar limpar também se o
            # PowerShell falhar depois de adicionar a regra.
            firewall_name = firewall_rule_name()
            create_firewall_rule(index, firewall_name, log)
        with Tftp(local=LOCAL if args.bind_local else None, log=log,
                  verbose=args.verbose or args.diagnostico) as tftp:
            if args.diagnostico:
                tftp.diagnostic()
                log("Reinicie o modo de recuperação antes de uma futura transferência.")
            else:
                tftp.upload(data)
                log("Aguarde pelo menos 180 segundos, SEM DESLIGAR a fonte.")
                for remaining in range(180, 0, -30):
                    log(f"Tempo de espera de segurança restante: {remaining} s.")
                    time.sleep(30)
                log("Verifique os LEDs e a inicialização normal do roteador.")
    except (Exception, KeyboardInterrupt):
        log_neighbors(index, log)
        if not args.diagnostico:
            log("Operação não confirmada. Se houve envio de dados, mantenha o roteador ligado por pelo menos 3 minutos.")
        else:
            log("Diagnóstico encerrado sem gravar firmware.")
        raise
    finally:
        if firewall_name is not None:
            try:
                remove_firewall_rule(firewall_name, log)
            except Exception as exc:
                log(f"ATENÇÃO: não foi possível confirmar a remoção da regra {firewall_name}: {exc}")
                log(f"Remoção manual (PowerShell administrador): Remove-NetFirewallRule -Name '{firewall_name}'")
        if created_arp:
            try:
                ps(f"Remove-NetNeighbor -InterfaceIndex {index} -IPAddress {ROUTER} -Confirm:$false")
                log("Entrada ARP temporária removida.")
            except Exception as exc:
                log(f"Falha ao remover ARP temporário: {exc}")
        if changed:
            try:
                netsh(["set", "address", f"name={index}", "source=dhcp", "store=active"], log)
                log("DHCP restaurado.")
            except Exception as exc:
                log(f"Falha ao restaurar DHCP: {exc}")
                log(f"Restauro manual: netsh interface ipv4 set address name={index} source=dhcp store=active")


def selftest(log=print):
    """Testes locais com servidor UDP simulado. Nenhum roteador é acessado."""
    for data in (bytes(i % 251 for i in range(777)), b"x"*1024):
        saved = []
        errors = []
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(("127.0.0.1", 0))
        server.settimeout(4)
        port = server.getsockname()[1]

        def mock():
            try:
                request, client = server.recvfrom(1024)
                assert request == WRQ
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
                    peer.bind(("127.0.0.1", 0))
                    peer.settimeout(4)
                    peer.sendto(struct.pack(">HH", 4, 0) + b"\0"*12, client)
                    buffer = bytearray()
                    expected = 1
                    while True:
                        packet, origin = peer.recvfrom(1024)
                        op, block = struct.unpack_from(">HH", packet)
                        assert origin == client and op == 3
                        if block == expected:
                            chunk = packet[4:]
                            buffer.extend(chunk)
                            expected += 1
                            if block == 1:
                                continue  # perder um ACK, forçando retransmissão
                            peer.sendto(struct.pack(">HH", 4, block) + b"\0"*8, client)
                            if len(chunk) < BLOCK_SIZE:
                                saved.append(bytes(buffer))
                                break
                        elif block == expected - 1:
                            peer.sendto(struct.pack(">HH", 4, block), client)
                        else:
                            raise AssertionError("Bloco fora de ordem.")
            except Exception as exc:
                errors.append(repr(exc))
            finally:
                server.close()

        thread = threading.Thread(target=mock, daemon=True)
        thread.start()
        with Tftp("127.0.0.1", port, timeout=.2, retries=4, log=lambda _: None) as client:
            assert client.upload(data) == len(data)
        thread.join(5)
        assert not errors and saved == [data], (errors, saved)
        log(f"OK {len(data)} bytes: socket sem bind, ACK preenchido, mudança de TID, retransmissão e bloco final.")

    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server.settimeout(4)
    port = server.getsockname()[1]
    seen = []
    def diag_server():
        try:
            packet, src = server.recvfrom(1024)
            assert packet == WRQ
            server.sendto(struct.pack(">HH", 4, 0), src)
            packet, _ = server.recvfrom(1024)
            seen.append(struct.unpack_from(">H", packet)[0])
        finally:
            server.close()
    worker = threading.Thread(target=diag_server, daemon=True)
    worker.start()
    with Tftp("127.0.0.1", port, timeout=.2, log=lambda _: None) as client:
        client.diagnostic()
    worker.join(5)
    assert seen == [5], seen
    log("OK diagnóstico: somente WRQ e encerramento ERROR, nenhum DATA.")
    log("AUTOTESTE APROVADO. Nenhum pacote enviado ao roteador.")


def main():
    parser = argparse.ArgumentParser(description=f"Recuperador W6-1500 v{VERSION}")
    parser.add_argument("firmware", nargs="?", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--validar", action="store_true", help="Valida a imagem offline.")
    modes.add_argument("--autoteste", action="store_true", help="Testa TFTP em loopback, sem roteador.")
    modes.add_argument("--diagnostico", action="store_true", help="Testa somente WRQ/ACK 0, sem DATA.")
    parser.add_argument("--manual", action="store_true", help="Não altera o IPv4 da interface.")
    parser.add_argument("--interface", type=int, help="Índice da Ethernet, por exemplo 12.")
    parser.add_argument("--mac", help="MAC do bootloader, para entrada ARP temporária opcional.")
    parser.add_argument("--bind-local", action="store_true", help="Força bind ao IP 192.168.1.2 (teste alternativo).")
    parser.add_argument("--sem-regra-firewall", action="store_true", help="Não cria regra de firewall (somente se a comunicação já estiver autorizada).")
    parser.add_argument("--verbose", action="store_true", help="Mostra todos os datagramas recebidos.")
    args = parser.parse_args()
    if args.autoteste:
        selftest()
        return 0
    print(f"RECUPERADOR W6-1500 | v{VERSION}\nFerramenta independente, não oficial.")
    log = Journal(Path.cwd() / f"recuperador-w6-1500-{datetime.now():%Y%m%d-%H%M%S-%f}.log")
    try:
        data = None
        if not args.diagnostico:
            path = args.firmware
            if path is None:
                name = input("Caminho do W61500.bin oficial: ").strip().strip('"')
                if not name:
                    log("Cancelado.")
                    return 0
                path = Path(name)
            data = validate(path, log)
        if args.validar:
            log("Validação offline concluída. Nenhum pacote enviado.")
            return 0
        run_windows(args, data, log)
        return 0
    except KeyboardInterrupt:
        log("Cancelado pelo usuário.")
        return 130
    except Exception as exc:
        log(f"ERRO: {exc or type(exc).__name__}")
        return 1
    finally:
        log.close()


if __name__ == "__main__":
    sys.exit(main())
