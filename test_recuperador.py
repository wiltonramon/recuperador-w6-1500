"""Testes de regressão locais. Não alteram Windows/firewall ou roteador."""
import argparse
from contextlib import ExitStack
import sys
import unittest
from unittest.mock import patch, MagicMock

from test_support import load_script, full_transfer
from tftp_loopback import simulate_upload, simulate_diagnostic
import io
from contextlib import redirect_stdout, redirect_stderr
import tempfile
from pathlib import Path

m = load_script("recuperador-w6-1500.py", "recuperador")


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
            if fault == "cleanup_interrupt" and label == "remove":
                raise KeyboardInterrupt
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

    def test_flash_wait_preserved(self):
        _, logs, err = self.simulate(mode="upload")
        self.assertIsNone(err)
        expected = [f"Tempo de espera de segurança restante: {sec} s." for sec in range(180,0,-30)]
        self.assertEqual([line for line in logs if line.startswith("Tempo de espera")], expected)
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
        self.assertIsNotNone(err)
        self.assertIn("Restauro da rede incompleto", str(err))
    def test_cleanup_failures_are_reported(self):
        for fault in ("arp_remove", "dhcp", "cleanup_interrupt"):
            with self.subTest(fault=fault):
                e, logs, err = self.simulate(fault=fault, mac=True)
                self.assertEqual(e[-3:], ["remove", "arp_remove", "dhcp"])
                self.assertIn("Restauro da rede incompleto", str(err))
                self.assertTrue(any("manual" in x.lower() for x in logs))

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



class MaintenanceTests(unittest.TestCase):
    def test_powershell_null(self):
        for value in ("", "null", "[]"):
            with patch.object(m, "ps", return_value=value):
                self.assertEqual(m.ps_rows("test"), [])
    
    def test_powershell_objects(self):
        for value in ('{"a":1}', '[{"a":1}]'):
            with patch.object(m, "ps", return_value=value):
                self.assertEqual(m.ps_rows("test"), [{"a":1}])

    def test_powershell_invalid_shape(self):
        for value in ("1", "[null]", '"text"'):
            with patch.object(m, "ps", return_value=value):
                with self.assertRaisesRegex(RuntimeError, "Resposta inesperada"):
                    m.ps_rows("test")

    def test_log_failure_does_not_abort(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as out:
            log = m.Journal(Path(d)/"test.log")
            original = log.file
            original.close()
            bad_file = MagicMock()
            bad_file.write.side_effect = OSError("disk full")
            bad_file.close.side_effect = OSError("close failed")
            log.file = bad_file
            log("primeiro")
            self.assertIsNone(log.file)
            log("segundo")
            log.close()
            self.assertIn("segundo", out.getvalue())
            self.assertIn("erro ao gravar", out.getvalue())

    def test_autoteste_failure_exit_code(self):
        with patch.object(m, "selftest", side_effect=AssertionError("simulated")), redirect_stderr(io.StringIO()) as out:
            self.assertEqual(m.main(["--autoteste"]), 1)
            self.assertIn("AUTOTESTE FALHOU", out.getvalue())

    def test_loopback_padded_repeated_first_and_empty_last(self):
        for data in (b"sample", b"x"*512, b"x"*777):
            with self.subTest(size=len(data)):
                result = simulate_upload(m.Tftp, data, padded=True, drop_first_ack=True)
                self.assertEqual(result.size, len(data))
                self.assertEqual(result.blocks, len(data)//512+1)

    def test_loopback_diagnostic(self):
        simulate_diagnostic(m.Tftp)

    def test_main_validation_offline(self):
        with patch.object(m, "Journal"), patch.object(m, "validate", return_value=b"image"), \
             patch.object(m, "run_windows") as run, redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(["sample.bin", "--validar"]), 0)
            run.assert_not_called()


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--firmware":
        full_transfer(m, sys.argv[2])
    else:
        unittest.main(verbosity=2)
