"""Servidor TFTP de teste, exclusivamente em loopback (127.0.0.1)."""
from dataclasses import dataclass
import hashlib
import socket
import struct
import threading

HOST = "127.0.0.1"
# Valores independentes da implementação do cliente, para detectar regressões.
EXPECTED_WRQ = b"\x00\x02firmware.bin\x00octet\x00"
BLOCK_SIZE = 512
HEADER = struct.Struct(">HH")
SERVER_TIMEOUT = 5.0


def require(condition, message):
    """As verificações permanecem ativas inclusive com python -O."""
    if not condition:
        raise AssertionError(message)


@dataclass(frozen=True)
class TransferResult:
    size: int
    blocks: int
    digest: str


def _socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind((HOST, 0))
        sock.settimeout(SERVER_TIMEOUT)
    except BaseException:
        sock.close()
        raise
    return sock


def _exchange(client_factory, serve, operate, *, timeout):
    """Inicia o servidor antes do cliente e aguarda sua conclusão."""
    with _socket() as server:
        port = server.getsockname()[1]
        errors = []
        results = []

        def worker():
            try:
                results.append(serve(server))
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        try:
            with client_factory(HOST, port, timeout=timeout, retries=4,
                                log=lambda _: None) as client:
                client_result = operate(client)
        finally:
            thread.join(SERVER_TIMEOUT + 1)
        require(not thread.is_alive(), "Servidor simulado não terminou.")
        if errors:
            raise AssertionError(f"Servidor simulado: {errors[0]}") from errors[0]
        require(len(results) == 1, "Servidor não retornou resultado.")
        return client_result, results[0]


def simulate_upload(client_factory, data, *, padded=False, drop_first_ack=False):
    """Valida a transferência integral, incluindo a retransmissão opcional."""
    require(bool(data), "O teste exige dados.")

    def serve(server):
        request, origin = server.recvfrom(1024)
        require(request == EXPECTED_WRQ, "WRQ diferente do protocolo esperado.")
        with _socket() as peer:
            suffix = b"\0" * 12 if padded else b""
            peer.sendto(HEADER.pack(4, 0) + suffix, origin)
            digest = hashlib.sha256()
            size = 0
            expected = 1
            last_chunk = None
            repeated_first = False
            while True:
                packet, source = peer.recvfrom(1024)
                require(source == origin and len(packet) >= HEADER.size,
                        "Datagrama DATA inválido.")
                opcode, block = HEADER.unpack_from(packet)
                chunk = packet[HEADER.size:]
                require(opcode == 3 and len(chunk) <= BLOCK_SIZE,
                        "DATA inválido.")
                if block == expected:
                    digest.update(chunk)
                    size += len(chunk)
                    expected += 1
                    last_chunk = chunk
                    if drop_first_ack and block == 1:
                        continue
                elif block == expected - 1:
                    require(chunk == last_chunk, "Retransmissão alterou os dados.")
                    repeated_first |= block == 1
                else:
                    raise AssertionError("Bloco fora de ordem.")
                peer.sendto(HEADER.pack(4, block) + suffix, origin)
                if len(chunk) < BLOCK_SIZE:
                    require(not drop_first_ack or repeated_first, "Retransmissão do bloco 1 não observada.")
                    return TransferResult(size, block, digest.hexdigest())

    sent, actual = _exchange(client_factory, serve, lambda client: client.upload(data),
                             timeout=.2 if drop_first_ack else 2.0)
    expected = TransferResult(len(data), len(data)//BLOCK_SIZE + 1,
                              hashlib.sha256(data).hexdigest())
    require(sent == len(data) and actual == expected, f"Transferência divergente: {actual}")
    return actual


def simulate_diagnostic(client_factory):
    """Confirma o WRQ e o encerramento por ERROR, sem nenhum DATA."""
    def serve(server):
        packet, origin = server.recvfrom(1024)
        require(packet == EXPECTED_WRQ, "WRQ de diagnóstico inválido.")
        server.sendto(HEADER.pack(4, 0), origin)
        packet, source = server.recvfrom(1024)
        require(source == origin and len(packet) >= HEADER.size,
                "Encerramento de diagnóstico inválido.")
        require(HEADER.unpack_from(packet) == (5, 0),
                "Diagnóstico enviou pacote diferente do ERROR.")
        return True

    _, result = _exchange(client_factory, serve, lambda client: client.diagnostic(),
                          timeout=.5)
    require(result, "Diagnóstico não confirmado.")


def run_selftest(client_factory, log=print):
    for data in (bytes(i % 251 for i in range(777)), b"x" * 1024):
        simulate_upload(client_factory, data, padded=True, drop_first_ack=True)
        log(f"OK {len(data)} bytes: ACK preenchido, mudança de TID, retransmissão e bloco final.")
    simulate_diagnostic(client_factory)
    log("OK diagnóstico: somente WRQ e encerramento ERROR, nenhum DATA.")
    log("AUTOTESTE APROVADO. Nenhum pacote enviado ao roteador.")
