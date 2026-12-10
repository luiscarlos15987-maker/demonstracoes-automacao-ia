from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from central import BASE, Central, load, price

ORDERS = load(BASE / "examples/pedidos.json")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.clock = 1000
        self.c = Central(":memory:", lambda: self.clock)
        self.addCleanup(self.c.db.close)
        self.job = self.c.receive(ORDERS[0])

    def draft_submit(self, ttl=900):
        self.c.draft(self.job)
        return self.c.submit(self.job, ttl)

    def test_lifecycle_and_no_duplicate(self):
        self.assertEqual(self.c.show(self.job)["etapa"], "RECEBIDO")
        view = self.draft_submit()
        h = view["hash_revisao"]
        with self.assertRaisesRegex(ValueError, "bloqueada"):
            self.c.act(self.job, h, "simular")
        self.assertEqual(self.c.act(self.job, h, "aprovar")["etapa"], "APROVADO")
        self.assertEqual(self.c.act(self.job, h, "simular")["etapa"], "ENVIO_SIMULADO")
        self.assertTrue(self.c.act(self.job, h, "simular")["repetido"])
        self.assertEqual(self.c.act(self.job, h, "concluir")["etapa"], "ENTREGA_CONCLUIDA")
        self.assertTrue(self.c.act(self.job, h, "simular")["repetido"])
        self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM simulacoes").fetchone()[0], 1)
        self.assertEqual([r["evento"] for r in self.c.history(self.job)], [
            "RECEBIDO", "RASCUNHO", "PENDENTE_APROVACAO", "APROVADO",
            "ENVIO_SIMULADO", "ENTREGA_CONCLUIDA",
        ])

    def test_approval_prices_content_and_recipient_change(self):
        h1 = self.draft_submit()["hash_revisao"]
        self.c.act(self.job, h1, "aprovar")
        changed = dict(ORDERS[0]["precos"], materiais_centavos=4000)
        updated = self.c.draft(self.job, "Novo escopo fictício.", recipient="cliente-demo-rosa",
                               pricing=changed)
        self.assertEqual(updated["versao"], 2)
        self.assertEqual(updated["preco_calculado_centavos"], 22880)
        self.assertEqual(updated["destinatario"], "cliente-demo-rosa")
        self.assertEqual(updated["conteudo"], "Novo escopo fictício.")
        self.assertNotEqual(updated["hash_revisao"], h1)
        for action in ("aprovar", "simular"):
            with self.assertRaisesRegex(ValueError, "divergente"):
                self.c.act(self.job, h1, action)
        self.c.submit(self.job)
        with self.assertRaisesRegex(ValueError, "bloqueada"):
            self.c.act(self.job, updated["hash_revisao"], "simular")

    def test_reject(self):
        h = self.draft_submit()["hash_revisao"]
        self.assertEqual(self.c.act(self.job, h, "rejeitar")["etapa"], "REJEITADO")
        with self.assertRaisesRegex(ValueError, "REJEITADO"):
            self.c.act(self.job, h, "simular")
        self.assertEqual(self.c.draft(self.job)["versao"], 2)

    def test_expire_pending_and_approved(self):
        h = self.draft_submit(2)["hash_revisao"]
        self.clock += 2
        with self.assertRaisesRegex(ValueError, "APROVACAO_EXPIRADA"):
            self.c.act(self.job, h, "aprovar")
        self.assertEqual(self.c.show(self.job)["etapa"], "APROVACAO_EXPIRADA")
        h = self.draft_submit(3)["hash_revisao"]
        self.c.act(self.job, h, "aprovar")
        self.clock += 3
        with self.assertRaisesRegex(ValueError, "APROVACAO_EXPIRADA"):
            self.c.act(self.job, h, "simular")
        self.assertEqual(self.c.history(self.job)[-1]["evento"], "APROVACAO_EXPIRADA")

    def test_mock_recovery(self):
        for status in ("429", "malformado"):
            with self.assertRaises(ValueError):
                self.c.draft(self.job, mode=status)
            self.assertEqual(self.c.show(self.job)["versao"], 0)
        self.assertEqual(sum(r["evento"] == "RASCUNHO_FALHOU"
                             for r in self.c.history(self.job)), 2)
        self.assertEqual(self.c.draft(self.job, "Proposta registrada manualmente.")["etapa"],
                         "RASCUNHO")

    def test_history_protected(self):
        self.draft_submit()
        for sql in ("DELETE FROM auditoria", "UPDATE revisoes SET conteudo='outro'"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.c.db.execute(sql)

    def test_price_units(self):
        p = ORDERS[0]["precos"]
        self.assertEqual(price(p), 22000)
        for bad in (True, -1, 10.1, "100"):
            with self.assertRaises(ValueError):
                price(dict(p, materiais_centavos=bad))
        with self.assertRaises(ValueError):
            price(dict(p, horas=2))
        with self.assertRaises(ValueError):
            self.c.receive(dict(ORDERS[0], destinatario="contato@exemplo.invalid"))

    def test_fixtures_and_contract(self):
        fixture = load(BASE / "examples/contrato-n8n.json")
        self.assertTrue(fixture["somente_mock"])
        self.assertEqual(fixture["transporte"], "nenhum")
        self.assertEqual(len(ORDERS), 3)
        self.assertEqual([price(order["precos"]) for order in ORDERS], [22000, 15750, 9800])
        view = self.draft_submit()
        for k, v in fixture["resposta_exemplo"].items():
            self.assertEqual(view[k], v, k)


class CliTests(unittest.TestCase):
    def test_three_offline_scenarios_persistent_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "demo.sqlite3")

            def run(*args, success=True):
                result = subprocess.run(
                    [sys.executable, str(BASE / "central.py"), "--db", db, *args],
                    capture_output=True, text=True, check=False, timeout=5,
                )
                self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
                return result.stdout

            import json
            start = time.perf_counter()
            board = run("demo")
            self.assertEqual(board.count("PENDENTE_APROVACAO"), 3)
            for i, (j, expected) in enumerate(zip(
                    (item["job_id"] for item in ORDERS),
                    ("ENTREGA_CONCLUIDA", "REJEITADO", "ENTREGA_CONCLUIDA")), 1):
                started = time.perf_counter()
                h = json.loads(run("show", j))["hash_revisao"]
                if i == 2:
                    run("rejeitar", j, h)
                else:
                    if i == 3:
                        run("draft", j, "--texto", "Atualização fictícia da proposta.")
                        run("simular", j, h, success=False)
                        h = json.loads(run("submit", j))["hash_revisao"]
                    run("aprovar", j, h)
                    run("simular", j, h)
                    run("concluir", j, h)
                self.assertEqual(json.loads(run("show", j))["etapa"], expected)
                print(f"  {j}: {time.perf_counter()-started:.3f}s; "
                      f"correções planejadas: {1 if i==3 else 0}; {expected}")
            self.assertIn("REJEITADO", run("demo"))
            print(f"  três casos via CLI: {time.perf_counter()-start:.3f}s")


if __name__ == "__main__":
    unittest.main()
