"""Offline-only proposal workflow. Run: python central.py --help"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

BASE = Path(__file__).resolve().parent
TOKEN = re.compile(r"[a-z0-9-]{1,40}", re.ASCII)
STATES = (
    "RECEBIDO", "RASCUNHO", "PENDENTE_APROVACAO", "APROVADO", "REJEITADO",
    "APROVACAO_EXPIRADA", "ENVIO_SIMULADO", "ENTREGA_CONCLUIDA",
)


def encode(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def seal(data):
    return hashlib.sha256(encode(data).encode("ascii")).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def whole(number, low, high):
    require(type(number) is int and low <= number <= high, "Valor inteiro fora dos limites.")
    return number


def line(value):
    require(type(value) is str and 1 <= len(value) <= 240 and value.isprintable(),
            "Use uma linha de texto com 1 a 240 caracteres imprimíveis.")
    return value


def price(p):
    """Integer centavos, work in 1/100 hour; round half up per labor/reserve."""
    require(isinstance(p, dict) and set(p) == {
        "centesimos_hora", "centavos_por_hora", "materiais_centavos",
        "despesas_centavos", "reserva_pb",
    }, "Unidades de preço inválidas.")
    labor = (whole(p["centesimos_hora"], 1, 100_000) *
             whole(p["centavos_por_hora"], 1, 1_000_000) + 50) // 100
    subtotal = (labor + whole(p["materiais_centavos"], 0, 100_000_000) +
                whole(p["despesas_centavos"], 0, 100_000_000))
    return subtotal + (subtotal * whole(p["reserva_pb"], 0, 10_000) + 5000) // 10_000


def mock_draft(summary, mode):
    if mode == "429":
        raise ValueError("Mock 429: sem nova tentativa automática; revise manualmente.")
    payload = {} if mode == "malformado" else {"texto": "Serviço proposto: " + summary}
    require(set(payload) == {"texto"}, "Mock inválido; revise manualmente.")
    return line(payload["texto"])


def mock_review(data):
    """One local checklist pass, with no authority to approve."""
    require(data["conteudo"] and price(data["precos"]) == data["preco_calculado_centavos"]
            and data["acao_proposta"] == "simular_envio" and data["requer_aprovacao"] is True,
            "Rascunho recusado pela revisão local.")
    return {"preco_conferido": True, "acao_apenas_simulada": True}


class Central:
    def __init__(self, db, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(db, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, estado TEXT NOT NULL, v INTEGER NOT NULL DEFAULT 0,
                resumo TEXT NOT NULL, destinatario TEXT NOT NULL, precos TEXT NOT NULL,
                hash TEXT, expira INTEGER
            );
            CREATE TABLE IF NOT EXISTS revisoes (
                id TEXT REFERENCES jobs, v INTEGER, conteudo TEXT NOT NULL, hash TEXT NOT NULL,
                PRIMARY KEY(id, v)
            );
            CREATE TABLE IF NOT EXISTS auditoria (
                seq INTEGER PRIMARY KEY, id TEXT REFERENCES jobs, instante INTEGER NOT NULL,
                evento TEXT NOT NULL, dados TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS simulacoes (
                id TEXT REFERENCES jobs, v INTEGER, hash TEXT UNIQUE, instante INTEGER NOT NULL,
                PRIMARY KEY(id,v)
            );
        """)
        for table in ("revisoes", "auditoria", "simulacoes"):
            for action in ("UPDATE", "DELETE"):
                self.db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS {table}_{action} BEFORE {action} ON {table} "
                    "BEGIN SELECT RAISE(ABORT, 'Historico somente de leitura'); END")

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.rollback()
            raise
        else:
            self.db.commit()

    def now(self):
        return int(self.clock())

    def event(self, job, event, data):
        self.db.execute("INSERT INTO auditoria(id,instante,evento,dados) VALUES (?,?,?,?)",
                        (job, self.now(), event, encode(data)))

    def job(self, job):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        require(row is not None, "Pedido não localizado.")
        return row

    def expire(self, row):
        if row["estado"] in {"PENDENTE_APROVACAO", "APROVADO"} and self.now() >= row["expira"]:
            self.db.execute("UPDATE jobs SET estado='APROVACAO_EXPIRADA' WHERE id=?", (row["id"],))
            self.event(row["id"], "APROVACAO_EXPIRADA", {"versao": row["v"], "hash": row["hash"]})
            return self.job(row["id"])
        return row

    def receive(self, order):
        require(isinstance(order, dict) and set(order) == {"job_id", "resumo", "destinatario",
                                                               "precos"}, "Pedido inválido.")
        job = order["job_id"]
        rec = order["destinatario"]
        require(isinstance(job, str) and TOKEN.fullmatch(job), "Identificador inválido.")
        require(isinstance(rec, str) and TOKEN.fullmatch(rec) and rec.startswith("cliente-demo-")
                and len(rec) > len("cliente-demo-"), "Apenas destinatário fictício cliente-demo-…")
        summary = line(order["resumo"])
        price(order["precos"])
        with self.tx():
            self.db.execute("INSERT INTO jobs(id,estado,resumo,destinatario,precos) VALUES(?,?,?,?,?)",
                            (job, "RECEBIDO", summary, rec, encode(order["precos"])))
            self.event(job, "RECEBIDO", {"resumo": summary})
        return job

    def draft(self, job, content=None, mode="ok", recipient=None, pricing=None):
        # The only generation/revision options are deterministic mock or manual.
        failure = None
        with self.tx():
            row = self.expire(self.job(job))
            require(row["estado"] not in {"ENVIO_SIMULADO", "ENTREGA_CONCLUIDA"},
                    "Após simular, abra outro pedido para alterar a proposta.")
            summary = row["resumo"]
            try:
                content = mock_draft(summary, mode) if content is None else line(content)
            except ValueError as exc:
                self.event(job, "RASCUNHO_FALHOU", {"motivo": str(exc), "versao": row["v"]})
                failure = str(exc)
            else:
                recipient = row["destinatario"] if recipient is None else recipient
                require(TOKEN.fullmatch(recipient) and recipient.startswith("cliente-demo-")
                        and len(recipient) > len("cliente-demo-"), "Destinatário fictício inválido.")
                pricing = json.loads(row["precos"]) if pricing is None else pricing
                data = {
                    "job_id": job, "versao": row["v"] + 1, "destinatario": recipient,
                    "resumo_sem_dados_pessoais": summary, "conteudo": content,
                    "preco_calculado_centavos": price(pricing), "precos": pricing,
                    "pendencias": [], "acao_proposta": "simular_envio", "requer_aprovacao": True,
                }
                digest = seal(data)
                self.db.execute("INSERT INTO revisoes VALUES(?,?,?,?)",
                                (job, data["versao"], encode(data), digest))
                self.db.execute(
                    "UPDATE jobs SET estado='RASCUNHO',v=?,hash=?,expira=NULL,"
                    "destinatario=?,precos=? WHERE id=?",
                    (data["versao"], digest, recipient, encode(pricing), job))
                self.event(job, "RASCUNHO", {"versao": data["versao"], "hash": digest,
                                             "substitui": row["hash"]})
        require(failure is None, failure)
        return self.show(job)

    def submit(self, job, ttl=900):
        ttl = whole(ttl, 1, 86_400)
        with self.tx():
            row = self.job(job)
            require(row["estado"] == "RASCUNHO", "Só é possível revisar um rascunho.")
            review = mock_review(self.snapshot(row))
            expiry = self.now() + ttl
            self.db.execute("UPDATE jobs SET estado='PENDENTE_APROVACAO',expira=? WHERE id=?",
                            (expiry, job))
            self.event(job, "PENDENTE_APROVACAO", {"versao": row["v"], "hash": row["hash"],
                                                   "expira_epoch": expiry, "revisao_mock": review})
        return self.show(job)

    def act(self, job, digest, action):
        failure = None
        with self.tx():
            row = self.expire(self.job(job))
            state = row["estado"]
            if digest != row["hash"]:
                failure = "Identificador de revisão divergente; confira a revisão atual."
            elif action == "simular" and state in {"ENVIO_SIMULADO", "ENTREGA_CONCLUIDA"}:
                return {"job_id": job, "etapa": state, "repetido": True}
            else:
                allowed = {
                    "aprovar": ("PENDENTE_APROVACAO", "APROVADO"),
                    "rejeitar": ("PENDENTE_APROVACAO", "REJEITADO"),
                    "simular": ("APROVADO", "ENVIO_SIMULADO"),
                    "concluir": ("ENVIO_SIMULADO", "ENTREGA_CONCLUIDA"),
                }
                before, after = allowed[action]
                if before != state:
                    failure = "Ação bloqueada no estado " + state + "."
                else:
                    data = self.snapshot(row)
                    require(seal(data) == digest, "Revisão inconsistente.")
                    stamp = {"hash": digest, "versao": row["v"], "operador": "operador-local"}
                    if action == "aprovar":
                        stamp["aprovado"] = data
                    if action == "simular":
                        proof = self.db.execute(
                            "SELECT dados FROM auditoria WHERE id=? AND evento='APROVADO' "
                            "ORDER BY seq DESC LIMIT 1", (job,)).fetchone()
                        require(proof and json.loads(proof[0]).get("aprovado") == data,
                                "Sem aprovação humana correspondente.")
                        self.db.execute("INSERT INTO simulacoes VALUES(?,?,?,?)",
                                        (job, row["v"], digest, self.now()))
                    self.db.execute("UPDATE jobs SET estado=? WHERE id=?", (after, job))
                    self.event(job, after, stamp)
        require(failure is None, failure)
        return self.show(job)

    def snapshot(self, row):
        if row["v"] == 0:
            return {
                "job_id": row["id"], "versao": 0, "destinatario": row["destinatario"],
                "resumo_sem_dados_pessoais": row["resumo"],
                "preco_calculado_centavos": price(json.loads(row["precos"])),
                "pendencias": ["Preparar rascunho"], "acao_proposta": "simular_envio",
                "requer_aprovacao": True,
            }
        rev = self.db.execute("SELECT conteudo FROM revisoes WHERE id=? AND v=?",
                              (row["id"], row["v"])).fetchone()
        return json.loads(rev[0])

    def show(self, job):
        with self.tx():
            row = self.expire(self.job(job))
            return dict(self.snapshot(row), etapa=row["estado"], hash_revisao=row["hash"],
                        expira_epoch=row["expira"])

    def history(self, job):
        self.show(job)
        return [dict(seq=r[0], instante_epoch=r[1], evento=r[2], dados=json.loads(r[3]))
                for r in self.db.execute(
                    "SELECT seq,instante,evento,dados FROM auditoria WHERE id=? ORDER BY seq",
                    (job,))]

    def board(self):
        rows = self.db.execute("SELECT id FROM jobs ORDER BY id").fetchall()
        lines = ["| Pedido | Revisão | Estado | Total (centavos) |",
                 "|---|---:|---|---:|"]
        for (job,) in rows:
            v = self.show(job)
            lines.append(f"| {job} | {v['versao']} | {v['etapa']} | {v['preco_calculado_centavos']} |")
        return "\n".join(lines)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="central-local.sqlite3", help="Banco local de demonstração")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("board")
    sub.add_parser("demo")
    sub.add_parser("receive").add_argument("json")
    for command in ("show", "history", "draft", "submit", "aprovar", "rejeitar", "simular", "concluir"):
        p = sub.add_parser(command)
        p.add_argument("job")
        if command == "draft":
            p.add_argument("--texto")
            p.add_argument("--mock", choices=("ok", "malformado", "429"), default="ok")
            p.add_argument("--destinatario")
            p.add_argument("--precos-json")
        elif command == "submit":
            p.add_argument("--ttl", type=int, default=900)
        elif command not in {"show", "history"}:
            p.add_argument("hash")
    a = parser.parse_args()
    c = None
    try:
        c = Central(a.db)
        if a.command == "demo":
            for item in load(BASE / "examples/pedidos.json"):
                j = item["job_id"]
                if c.db.execute("SELECT 1 FROM jobs WHERE id=?", (j,)).fetchone() is None:
                    c.receive(item)
                    c.draft(j)
                    c.submit(j)
            out = c.board()
        elif a.command == "board":
            out = c.board()
        elif a.command == "receive":
            out = c.show(c.receive(load(a.json)))
        elif a.command == "draft":
            out = c.draft(a.job, a.texto, a.mock, a.destinatario,
                          load(a.precos_json) if a.precos_json else None)
        elif a.command == "submit":
            out = c.submit(a.job, a.ttl)
        elif a.command in {"show", "history"}:
            out = getattr(c, a.command)(a.job)
        else:
            out = c.act(a.job, a.hash, a.command)
        print(out if isinstance(out, str) else json.dumps(out, ensure_ascii=True, indent=2))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("Erro:", exc, file=sys.stderr)
        return 1
    finally:
        if c is not None:
            c.db.close()
    return 0


if __name__ == "__main__":
    sys.exit(cli())
