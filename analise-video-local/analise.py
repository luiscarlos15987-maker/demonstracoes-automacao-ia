#!/usr/bin/env python3
"""Organiza sugestões de cortes a partir de legendas locais fornecidas."""
import argparse
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import html
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

EXEMPLO = """1
00:00:01,000 --> 00:00:05,000
Um cabo escapa atrás da mesa.

2
00:00:05,300 --> 00:00:09,000
Primeiro, compare a largura da abertura.

3
00:00:09,400 --> 00:00:13,000
Depois, passe o cabo pelo guia sem apertar.

4
00:00:13,400 --> 00:00:17,000
Por fim, confira se o cabo pode se mover.
"""
MAX_LEGENDAS_BYTES = 512 * 1024
MAX_CUES = 3000
MAX_VIDEO_BYTES = 256 * 1024 * 1024
MIN_CORTE_MS = 12000
MAX_CORTE_MS = 35000
MAX_SILENCIO_MS = 1500
CUE_RE = re.compile(r"^(\S+)[ \t]+-->[ \t]+(\S+)(?:[ \t]+[^\n]*)?$")
TS_RE = re.compile(r"(?:(\d{2}):)?([0-5]\d):([0-5]\d)([.,])(\d{3})", re.ASCII)
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
WORD_RE = re.compile(r"\b[^\W_]+\b", re.UNICODE)


class EntradaInvalida(ValueError):
    """O arquivo ou os dados fornecidos não atendem ao formato local."""


@dataclass(frozen=True)
class Legenda:
    inicio: int
    fim: int
    texto: str


def arquivo_local(arg, extensoes):
    if arg.startswith(("//", "\\")) or (SCHEME_RE.match(arg) and not DRIVE_RE.match(arg)):
        raise EntradaInvalida("Use um caminho de arquivo local, sem URL ou pasta de rede.")
    if not arg or any(ord(c) < 32 for c in arg):
        raise EntradaInvalida("Caminho inválido.")
    # Evita fluxos alternativos NTFS e caminhos de unidade relativos (C:arquivo).
    sem_unidade = arg[2:] if DRIVE_RE.match(arg) else arg
    if ":" in sem_unidade:
        raise EntradaInvalida("O caminho precisa apontar para um arquivo comum.")
    p = Path(arg)
    if p.suffix.lower() not in extensoes:
        raise EntradaInvalida("Extensão não suportada: esperado " + ", ".join(sorted(extensoes)))
    try:
        # Inspeciona antes de abrir: pastas, FIFOs e outros dispositivos não servem.
        if not stat.S_ISREG(p.lstat().st_mode):
            raise EntradaInvalida("Use um arquivo comum, sem link simbólico.")
        abs_path = p.resolve(strict=True)
        if abs_path.suffix.lower() not in extensoes or str(abs_path).startswith(("//", "\\\\")):
            raise EntradaInvalida("Use um arquivo local com extensão suportada.")
        return abs_path
    except (OSError, RuntimeError) as exc:
        raise EntradaInvalida("Arquivo local não pode ser acessado.") from exc


def ler_legendas(path):
    try:
        with path.open("rb") as fp:
            b = fp.read(MAX_LEGENDAS_BYTES + 1)
        if len(b) > MAX_LEGENDAS_BYTES:
            raise EntradaInvalida("Limite de 512 KiB para legendas.")
        return b.decode("utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise EntradaInvalida("A legenda precisa estar acessível e codificada em UTF-8.") from exc


def tempo(value, suffix):
    m = TS_RE.fullmatch(value)
    if not m or (suffix == ".srt" and (m[1] is None or m[4] != ",")) or (suffix == ".vtt" and m[4] != "."):
        raise EntradaInvalida("Marca de tempo inválida.")
    return ((int(m[1] or 0) * 60 + int(m[2])) * 60 + int(m[3])) * 1000 + int(m[5])


def texto_simples(lines):
    flat = " ".join(lines)
    flat = html.unescape(re.sub(r"<[^>\n]*>", "", flat))
    return " ".join("".join(c for c in flat if c.isprintable()).split())


def parse(raw, suffix):
    if suffix not in {".srt", ".vtt"} or len(raw.encode("utf-8")) > MAX_LEGENDAS_BYTES:
        raise EntradaInvalida("Formato inválido ou legenda acima de 512 KiB.")
    raw = raw.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = re.split(r"\n[ \t]*\n+", raw)
    if suffix == ".vtt":
        if not re.fullmatch(r"WEBVTT(?:[ \t].*)?", blocks[0].split("\n")[0]):
            raise EntradaInvalida("WebVTT precisa começar por WEBVTT.")
        blocks = blocks[1:]
    cues = []
    for block in blocks:
        lines = block.splitlines()
        if not lines:
            continue
        if suffix == ".vtt" and re.fullmatch(r"NOTE(?:[ \t].*)?|STYLE|REGION", lines[0]):
            continue
        at = 0 if "-->" in lines[0] else 1
        m = CUE_RE.fullmatch(lines[at].strip()) if len(lines) > at else None
        if not m or (suffix == ".srt" and at == 1 and not lines[0].isascii()) or (
                suffix == ".srt" and at == 1 and not lines[0].isdigit()):
            raise EntradaInvalida("Bloco de legenda sem marca de tempo válida.")
        a, b = [tempo(m[i], suffix) for i in (1, 2)]
        if b <= a or (cues and a < cues[-1].inicio):
            raise EntradaInvalida("Tempos invertidos ou fora de ordem.")
        label = texto_simples(lines[at+1:])
        if not label:
            raise EntradaInvalida("Bloco de legenda sem texto.")
        cues.append(Legenda(a, b, label))
        if len(cues) > MAX_CUES:
            raise EntradaInvalida("Limite de 3.000 blocos de legenda.")
    if not cues:
        raise EntradaInvalida("Nenhuma legenda foi encontrada.")
    return cues


def formatar(ms):
    sec, mil = divmod(ms, 1000)
    horas, resto = divmod(sec, 3600)
    minu, seg = divmod(resto, 60)
    return f"{horas:02}:{minu:02}:{seg:02}.{mil:03}"


def metadados(path):
    # FFprobe já instalado é opcional; sem procura via Internet/instalação.
    binario = shutil.which("ffprobe")
    if not binario:
        raise EntradaInvalida("FFprobe não encontrado; remova --video para analisar só a legenda.")
    ext = path.suffix.lower()
    demuxer = "mov" if ext in {".mp4", ".mov"} else "matroska"
    args = [binario, "-v", "error", "-protocol_whitelist", "file",
            "-max_alloc", "67108864", "-f", demuxer]
    if demuxer == "mov":
        args += ["-enable_drefs", "0"]
    args += ["-select_streams", "v:0", "-show_entries", "stream=codec_type,width,height:format=duration",
             "-of", "json", "-i", str(path)]
    try:
        res = subprocess.run(args, shell=False, timeout=12, check=True,
                             capture_output=True, encoding="utf-8", errors="strict",
                             cwd=path.parent)
        data = json.loads(res.stdout)
        if len(data["streams"]) != 1 or data["streams"][0]["codec_type"] != "video":
            raise ValueError
        s = data["streams"][0]
        duracao = Decimal(data["format"]["duration"])
        if not duracao.is_finite() or not Decimal(0) < duracao <= Decimal(360000):
            raise ValueError
        if any(type(s[k]) is not int or not 0 < s[k] <= 16384 for k in ("width", "height")):
            raise ValueError
        duracao_ms = int(duracao * 1000)
        if duracao_ms < 1:
            raise ValueError
        return {"duracao_ms": duracao_ms, "largura": s["width"], "altura": s["height"]}
    except (ValueError, TypeError, KeyError, InvalidOperation, OSError, subprocess.SubprocessError) as exc:
        raise EntradaInvalida("FFprobe não conseguiu confirmar a duração e a resolução de um vídeo válido.") from exc


def relatorio(cues, meta, limite):
    if not 1 <= limite <= 10 or not cues:
        raise EntradaInvalida("São necessárias legendas e um limite entre 1 e 10.")
    if meta is not None and max(c.fim for c in cues) > meta["duracao_ms"]:
        raise EntradaInvalida("As legendas ultrapassam a duração verificada do vídeo.")
    grupos, grupo, fim = [], [], -1
    for cue in cues:
        # Uma legenda maior que o corte não deve ser truncada.
        if cue.fim - cue.inicio > MAX_CORTE_MS or (grupo and (
                cue.inicio - fim > MAX_SILENCIO_MS or cue.fim - grupo[0].inicio > MAX_CORTE_MS)):
            if grupo:
                grupos.append((grupo, fim))
            grupo, fim = [], -1
        if cue.fim - cue.inicio <= MAX_CORTE_MS:
            grupo.append(cue)
            fim = max(fim, cue.fim)
    if grupo:
        grupos.append((grupo, fim))
    opcoes = []
    fim_anterior = -1
    for g, fim in grupos:
        inicio = g[0].inicio
        duracao = fim - inicio
        if duracao < MIN_CORTE_MS or inicio < fim_anterior:
            continue
        fala = " ".join(x.texto for x in g)
        contagem = len(WORD_RE.findall(fala))
        if not contagem:
            continue
        opcoes.append({
            "inicio": formatar(inicio), "fim": formatar(fim),
            "inicio_ms": inicio, "fim_ms": fim, "duracao_ms": duracao,
            "total_palavras": contagem, "texto": fala[:500],
            "motivo": "Trecho com legendas próximas; confira se a ideia funciona fora do contexto."
        })
        fim_anterior = fim
    opcoes.sort(key=lambda x: (-x["total_palavras"], x["inicio_ms"]))
    return {"schema": 1, "origem": "legendas_fornecidas", "total_legendas": len(cues),
            "video": meta, "candidatos": opcoes[:limite],
            "aviso": "Sugestões por regras locais. Não transcreve, não corta, não publica e não prevê engajamento."}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    choice = ap.add_mutually_exclusive_group(required=True)
    choice.add_argument("--legenda", metavar="SRT_OU_VTT")
    choice.add_argument("--exemplo", action="store_true", help="usa legendas sintéticas, sem vídeo")
    ap.add_argument("--video", metavar="ARQUIVO", help="opcional: MP4, MOV, MKV ou WebM para validar duração")
    ap.add_argument("--limite", type=int, choices=range(1, 11), default=3)
    args = ap.parse_args(argv)
    try:
        if args.exemplo:
            if args.video:
                raise EntradaInvalida("O exemplo sintético não se combina com --video.")
            txt, ext = EXEMPLO, ".srt"
        else:
            legenda = arquivo_local(args.legenda, {".srt", ".vtt"})
            txt, ext = ler_legendas(legenda), legenda.suffix.lower()
        cues = parse(txt, ext)
        info = None
        if args.video:
            vid = arquivo_local(args.video, {".mp4", ".mov", ".mkv", ".webm"})
            if not 0 < vid.stat().st_size <= MAX_VIDEO_BYTES:
                raise EntradaInvalida("O vídeo precisa ter entre 1 byte e 256 MiB.")
            info = metadados(vid)
        # ASCII escapa acentos, controles e caracteres especiais: compatível com consoles antigos.
        print(json.dumps(relatorio(cues, info, args.limite), ensure_ascii=True, indent=2))
        return 0
    except (EntradaInvalida, OSError) as exc:
        print("Entrada recusada: " + (str(exc) if isinstance(exc, EntradaInvalida) else "erro ao ler arquivo local."), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
