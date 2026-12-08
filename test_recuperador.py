"""Testes de regressão locais. Não alteram Windows/firewall ou roteador."""
import argparse
from contextlib import ExitStack
import importlib.util
import hashlib
from pathlib import Path
import socket
import struct
import sys
import threading
import unittest
from unittest.mock import patch, MagicMock

spec = importlib.util.spec_from_file_location("recuperador", Path(__file__).with_name("recuperador-w6-1500.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class FirewallTests(unittest.TestCase):
    def test_scoped_rule_and_exact_removal(self):
        name = m.firewall_rule_name()
        self.assertRegex(name, r"^W61500-[0-9a-f]{32}$")
        self.assertNotEqual(name, m.firewall_rule_name())
        with patch.object(m, "ps") as ps, patch.object(m.sys, "executable", r"C:\Users\Usuario\AppData\Local\Programs\Python\Python315\python.exe"):
            m.create_firewall_rule(12, name, lambda _: None)
            cmd = ps.call_args.args[0]
            for token in (
                    "Get-NetIPInterface -InterfaceIndex 12 -AddressFamily IPv4",
                    f"New-NetFirewallRule -Name '{name}'",
                    "-Direction Inbound -Action Allow -Protocol UDP",
                    r"-Program 'C:\Users\Usuario\AppData\Local\Programs\Python\Python315\python.exe'",
                    "-LocalAddress 192.168.1.2 -RemoteAddress 192.168.1.6",
                    "-InterfaceAlias $iface -Profile Any"):
                self.assertIn(token, cmd)
            self.assertNotIn("Set-NetFirewallProfile", cmd)
            m.remove_firewall_rule(name, lambda _: None)
            self.assertEqual(ps.call_args.args[0], f"Remove-NetFirewallRule -Name '{name}' -ErrorAction Stop")

    def test_quotes_and_validation(self):
        with patch.object(m, "ps") as ps, patch.object(m.sys, "executable", r"C:\O'Neil\Python\python.exe"):
            m.create_firewall_rule(12, m.firewall_rule_name(), lambda _: None)
            self.assertIn(r"-Program 'C:\O''Neil\Python\python.exe'", ps.call_args.args[0])
            with self.assertRaises(ValueError):
                m.create_firewall_rule(12, "*", lambda _: None)
            with self.assertRaises(ValueError):
                m.remove_firewall_rule("*", lambda _: None)


class WorkflowTests(unittest.TestCase):
    def simulate(self, *, mode="diagnostic", fault=None, manual=False, skip=False, cancel=False, elevated=True, mac=False):
        events = []
        logs = []
        name = m.firewall_rule_name()
        args = argparse.Namespace(interface=12, manual=manual, mac="56-AA-A5-5A-7D-E8" if mac else None,
            diagnostico=(mode == "diagnostic"), bind_local=False, verbose=False, sem_regra_firewall=skip)
        def event(label):
            events.append(label)
            if fault == label:
                raise RuntimeError(label)
            if fault == "interrupt" and label == "diagnostic":
                raise KeyboardInterrupt
        def netsh(cmd, log):
            event("static" if "source=static" in cmd else "dhcp")
        def ps(cmd):
            event("arp_remove")
        with ExitStack() as s:
            # Mock apenas os atributos de plataforma usados pelo fluxo. Não executa netsh ou PowerShell.
            s.enter_context(patch.object(m, "os", MagicMock(name="os")))
            m.os.name = "nt"
            s.enter_context(patch.object(m.ctypes, "windll", MagicMock(), create=True))
            m.ctypes.windll.shell32.IsUserAnAdmin.return_value = elevated
            s.enter_context(patch.object(m, "choose_adapter", return_value=12))
            s.enter_context(patch.object(m, "get_dhcp", return_value=not manual))
            s.enter_context(patch.object(m, "has_ip", return_value=True))
            s.enter_context(patch.object(m, "verify_route", side_effect=lambda *_: event("route")))
            s.enter_context(patch.object(m, "log_neighbors", side_effect=lambda *_: event("neighbors")))
            s.enter_context(patch.object(m, "prepare_static_neighbor", side_effect=lambda *_: (event("arp_create"), True)[1]))
            s.enter_context(patch.object(m, "firewall_rule_name", return_value=name))
            create = s.enter_context(patch.object(m, "create_firewall_rule", side_effect=lambda *_: event("create")))
            remove = s.enter_context(patch.object(m, "remove_firewall_rule", side_effect=lambda *_: event("remove")))
            s.enter_context(patch.object(m, "netsh", side_effect=netsh))
            s.enter_context(patch.object(m, "ps", side_effect=ps))
            s.enter_context(patch.object(m.time, "sleep"))
            s.enter_context(patch("builtins.input", side_effect=["NAO" if cancel else ("DIAGNOSTICAR" if mode=="diagnostic" else "RECUPERAR"), ""]))
            tc = s.enter_context(patch.object(m, "Tftp"))
            client = tc.return_value.__enter__.return_value
            client.diagnostic.side_effect=lambda: event("diagnostic")
            client.upload.side_effect=lambda _: event("upload")
            err=None
            try:
                m.run_windows(args, b"test", logs.append)
            except (KeyboardInterrupt, RuntimeError) as e:
                err=e
            if create.called:
                self.assertEqual(create.call_args.args[:2], (12,name))
            if remove.called:
                self.assertEqual(remove.call_args.args[0], name)
            return events, logs, err

    def test_success(self):
        e, _, err = self.simulate()
        self.assertIsNone(err)
        self.assertEqual(e, ["static","route","neighbors","create","diagnostic","remove","dhcp"])
    def test_upload_success(self):
        e, _, err = self.simulate(mode="upload")
        self.assertIsNone(err)
        self.assertEqual(e, ["static","route","neighbors","create","upload","remove","dhcp"])
    def test_failure(self):
        for fault in ("diagnostic","upload","interrupt","create","route"):
            with self.subTest(fault=fault):
                e, _, err = self.simulate(fault=fault, mode="upload" if fault=="upload" else "diagnostic", mac=True)
                self.assertIsNotNone(err)
                self.assertEqual(e[-1],"dhcp")
                if fault!="route":
                    self.assertEqual(e[-3:-1], ["remove", "arp_remove"])
                else:
                    self.assertNotIn("create", e)
                if fault=="create":
                    self.assertNotIn("diagnostic",e)
    def test_cleanup_failure(self):
        e, logs, err = self.simulate(fault="remove",mac=True)
        self.assertEqual(e[-3:], ["remove","arp_remove","dhcp"])
        self.assertTrue(any("Remoção manual" in x for x in logs))
    def test_cancel(self):
        e, _, err = self.simulate(cancel=True)
        self.assertEqual(e,[])
        self.assertIsNone(err)
    def test_manual_optout(self):
        e, _, err = self.simulate(manual=True,skip=True,elevated=False)
        self.assertEqual(e,["route","neighbors","diagnostic"])
        self.assertIsNone(err)
    def test_manual_with_rule_requires_admin(self):
        e, _, err = self.simulate(manual=True,elevated=False)
        self.assertEqual(e,[])
        self.assertIsNotNone(err)
    def test_manual_with_rule(self):
        e, _, err = self.simulate(manual=True)
        self.assertEqual(e,["route","neighbors","create","diagnostic","remove"])
        self.assertIsNone(err)


def full_transfer(path):
    data = m.validate(Path(path), lambda _: None)
    server=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    server.bind(("127.0.0.1",0))
    server.settimeout(5)
    port=server.getsockname()[1]
    results=[]
    errors=[]
    def serve():
        try:
            packet,src=server.recvfrom(1024)
            assert packet==m.WRQ
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as peer:
                peer.bind(("127.0.0.1",0))
                peer.settimeout(5)
                peer.sendto(b"\x00\x04\x00\x00",src)
                digest=hashlib.sha256()
                received=0
                block=1
                while True:
                    packet,origin=peer.recvfrom(1024)
                    assert origin==src
                    assert struct.unpack_from("!HH",packet)==(3,block)
                    chunk=packet[4:]
                    digest.update(chunk)
                    received+=len(chunk)
                    peer.sendto(struct.pack("!HH",4,block),src)
                    if len(chunk)<512: break
                    block+=1
                results.append((received,block,digest.hexdigest()))
        except Exception as exc:
            errors.append(repr(exc))
        finally:
            server.close()
    t=threading.Thread(target=serve,daemon=True)
    t.start()
    with m.Tftp("127.0.0.1",port,timeout=2,log=lambda _:None) as client:
        assert client.upload(data)==len(data)
    t.join(6)
    expected = (len(data), len(data)//m.BLOCK_SIZE+1, hashlib.sha256(data).hexdigest())
    assert not errors and results == [expected], (errors, results)
    print(f"OK transferência integral simulada: {expected[0]:,} bytes, {expected[1]:,} blocos, SHA-256 {expected[2].upper()}.")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--firmware":
        full_transfer(sys.argv[2])
    else:
        unittest.main(verbosity=2)
