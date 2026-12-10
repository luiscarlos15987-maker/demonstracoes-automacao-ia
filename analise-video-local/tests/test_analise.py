import unittest
from unittest.mock import patch, Mock
from pathlib import Path
import analise
class Testes(unittest.TestCase):
    def test_recorte_fixture(self):
        cues = analise.parse(analise.EXEMPLO, ".srt")
        out = analise.relatorio(cues, None, 3)
        self.assertEqual(out["origem"], "legendas_fornecidas")
        self.assertEqual(out["total_legendas"], 4)
        self.assertEqual(out["candidatos"][0]["inicio"], "00:00:01.000")
        self.assertEqual(out["candidatos"][0]["fim"], "00:00:17.000")
        self.assertEqual(out["candidatos"][0]["duracao_ms"], 16000)
        self.assertEqual(len(out["candidatos"]), 1)
    def test_vtt_note_config(self):
        raw = "WEBVTT\n\nNOTE anotação\nignorar\n\nid-1\n00:01.000 --> 00:14.000 align:start\n<b>Frase ilustrativa.</b>\n"
        out = analise.relatorio(analise.parse(raw, ".vtt"), None, 3)
        self.assertEqual(out["candidatos"][0]["texto"], "Frase ilustrativa.")
    def test_recusa_tempo_invalido(self):
        for case in ["00:00:08,000 --> 00:00:02,000", "00:99:08,000 --> 01:00:00,000"]:
            with self.subTest(case=case), self.assertRaises(analise.EntradaInvalida):
                analise.parse("1\n" + case + "\nlegenda", ".srt")
    def test_recusa_legendagem_acima_do_limite(self):
        with self.assertRaises(analise.EntradaInvalida):
            analise.parse("x" * (analise.MAX_LEGENDAS_BYTES + 1), ".srt")
    def test_recusa_url_inclusive_com_extensao(self):
        for path in ["https://example.test/a.srt", "file:/tmp/a.srt", "\\\\server\\pasta\\a.srt", "//server/pasta/a.srt"]:
            with self.subTest(path=path), self.assertRaises(analise.EntradaInvalida):
                analise.arquivo_local(path, {".srt"})
    def test_recusa_extension(self):
        with self.assertRaises(analise.EntradaInvalida):
            analise.arquivo_local("arquivo.js", {".srt"})
    def test_nao_interpreta_srt_invalido_como_sucesso(self):
        with self.assertRaises(analise.EntradaInvalida):
            analise.parse("1\nlegenda sem marca de tempo", ".srt")
    def test_candidato_nao_quebra_legenda(self):
        cues = analise.parse("1\n00:00:01,000 --> 00:01:01,000\nfala longa\n", ".srt")
        self.assertEqual(analise.relatorio(cues, None, 3)["candidatos"], [])
    def test_pausa_grande_nao_funde_assuntos(self):
        raw = "1\n00:00:01,000 --> 00:00:13,000\nfrase primeira\n\n2\n00:00:20,000 --> 00:00:32,000\nfrase segunda"
        out = analise.relatorio(analise.parse(raw, ".srt"), None, 3)
        self.assertEqual(len(out["candidatos"]), 2)
    def test_validacao_contra_duracao(self):
        with self.assertRaises(analise.EntradaInvalida):
            analise.relatorio(analise.parse(analise.EXEMPLO, ".srt"), {"duracao_ms": 8000}, 3)
    def test_probe_restringe_protocolos_sem_shell(self):
        ret = Mock(stdout='{"format":{"duration":"17.456"},"streams":[{"codec_type":"video","width":1080,"height":1920}]}')
        with patch("analise.shutil.which", return_value="/usr/bin/ffprobe"), patch("analise.subprocess.run", return_value=ret) as run:
            self.assertEqual(analise.metadados(Path("/tmp/exemplo.mp4")), {"duracao_ms":17456,"largura":1080,"altura":1920})
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("-protocol_whitelist") + 1], "file")
        self.assertEqual(args[args.index("-enable_drefs") + 1], "0")
        self.assertEqual(args[args.index("-f") + 1], "mov")
        self.assertEqual(args[-1], "/tmp/exemplo.mp4")
        self.assertEqual(run.call_args.kwargs["shell"], False)
    def test_probe_invalido(self):
        ret = Mock(stdout='{"format":{"duration":"NaN"},"streams":[{"codec_type":"video","width":1080,"height":1920}]}')
        with patch("analise.shutil.which", return_value="/usr/bin/ffprobe"), patch("analise.subprocess.run", return_value=ret), self.assertRaises(analise.EntradaInvalida):
            analise.metadados(Path("/tmp/exemplo.mp4"))
    def test_sem_modificar_arquivo(self):
        with patch("analise.shutil.which", return_value=None), self.assertRaisesRegex(analise.EntradaInvalida, "FFprobe"):
            analise.metadados(Path("/tmp/exemplo.mp4"))
