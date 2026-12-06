"""Testes dos carregadores de configuração, sem interface gráfica."""
import tempfile
import unittest
from pathlib import Path

from engine import Simulacao
from models import TCB
import parser


PASTA = Path(__file__).resolve().parent


class TestConfigTexto(unittest.TestCase):
    def carregar(self, texto):
        with tempfile.TemporaryDirectory(dir=PASTA) as pasta:
            caminho = Path(pasta) / 'entrada.txt'
            caminho.write_text(texto, encoding='utf-8')
            return parser.carregar_configuracao(caminho)

    def test_b_com_e_sem_terminador(self):
        for terminador in ('', ';'):
            with self.subTest(terminador=terminador):
                estado, algoritmo, avisos = self.carregar(
                    f'RM;2;1{terminador}\n'
                    f'1;2DD4BF;7;1;-5;3;2, 7,13{terminador}\n'
                    f'2;60A5FA;0;1;4;4{terminador}\n'
                    f'3;C084FC;0;1;0;0;{terminador}\n'
                )
                self.assertEqual((estado.tick, algoritmo, avisos), (0, 'RM', []))
                self.assertEqual([t.periodo for t in estado.tarefas], [-5, 4, 0])
                esporadica, periodica, aperiodica = estado.tarefas
                self.assertEqual(esporadica.ingresso, 7)
                self.assertEqual(esporadica.instantes_relativos, [2, 7, 13])
                self.assertEqual(periodica.instantes_relativos, [])
                self.assertEqual(aperiodica.instantes_relativos, [])
                self.assertEqual(esporadica.ocorrencias_pendentes, [])
                self.assertIsNot(esporadica.instantes_relativos, esporadica.ocorrencias_pendentes)

    def test_b_aceita_100_instantes_incluindo_zero(self):
        instantes = list(range(0, 500, 5))
        lista = ','.join(map(str, instantes))
        estado, _, _ = self.carregar(f'EDF;0;1\n1;2DD4BF;4;1;-5;3;{lista}\n')
        self.assertEqual(len(estado.tarefas[0].instantes_relativos), 100)
        self.assertEqual(estado.tarefas[0].instantes_relativos, instantes)

    def test_b_rejeita_listas_invalidas_com_linha_fisica_e_sugestao(self):
        casos = (
            (-5, '', 'lista esporádica vazia', 'ingresso'),
            (-5, '7,2', 'fora de ordem', '0,5'),
            (-5, '0,4', 'intervalo mínimo de 5', '0,5'),
            (-5, '0,0', 'intervalo mínimo de 5', '0,5'),
            (-5, '0,-5', 'não negativo', 'como 0'),
            (-5, '0,5.0', 'inteiro não negativo', 'como 0'),
            (-5, '0,1_0', 'inteiro não negativo', 'como 0'),
            (-5, '0,', 'inteiro não negativo', 'como 0'),
            (-5, ','.join(map(str, range(0, 505, 5))), '101', 'reduza para até 100'),
            (0, '0', 'aperiódica', 'deixe a lista vazia'),
        )
        for periodo, lista, motivo, sugestao in casos:
            with self.subTest(periodo=periodo, motivo=motivo, lista=lista):
                with self.assertRaises(ValueError) as erro:
                    self.carregar(f'\nEDF;0;1\n\n1;2DD4BF;7;1;{periodo};3;{lista};\n')
                mensagem = str(erro.exception)
                self.assertTrue(mensagem.startswith('Linha 4: '), mensagem)
                self.assertIn(motivo, mensagem.lower())
                self.assertIn(sugestao, mensagem.lower())
                if not lista:
                    self.assertIn('0', mensagem)

    def test_esporadica_aceita_lista_e_periodica_recusa(self):
        estado, _, avisos = self.carregar('RM;0;1\n1;2DD4BF;0;1;-5;5;0,5\n')
        self.assertEqual(estado.tarefas[0].instantes_relativos, [0, 5])
        self.assertEqual(avisos, [])
        with self.assertRaisesRegex(ValueError, 'Linha 2: .*lista'):
            self.carregar('RM;0;1\n1;2DD4BF;0;1;5;5;0,5\n')

    def test_tcb_mantem_construtor_de_seis_argumentos(self):
        primeira = TCB(1, '#2DD4BF', 0, 1, 5, 5)
        segunda = TCB(2, '#60A5FA', 0, 1, 5, 5)
        self.assertEqual(primeira.instantes_relativos, [])
        self.assertEqual(primeira.ocorrencias_pendentes, [])
        self.assertIsNot(primeira.instantes_relativos, segunda.instantes_relativos)


class TestConfiguracoesIncluidas(unittest.TestCase):
    def test_b_exemplo_edf_preserva_aperiodica_sem_executar(self):
        estado, algoritmo, avisos = parser.carregar_configuracao(PASTA / 'exemplo_edf.txt')
        self.assertEqual((estado.tick, algoritmo, avisos), (0, 'EDF', []))
        self.assertEqual([t.id for t in estado.tarefas], [1, 2, 3, 5])
        aperiodica = estado.tarefas[-1]
        self.assertEqual((aperiodica.periodo, aperiodica.prazo), (0, 0))
        self.assertEqual(aperiodica.instantes_relativos, [])
        self.assertEqual(aperiodica.ocorrencias_pendentes, [])

    def test_leitura_e_admissao_dos_cinco_arquivos(self):
        casos = (
            ('configuracao.txt', 'RM', [1, 2, 3], 185),
            ('exemplo_edf.txt', 'EDF', [1, 2, 3, 5], 94),
            ('rm-perda-prazo.txt', 'RM', [1, 2], None),
            ('edf-prazos.txt', 'EDF', [1, 2], None),
            ('sobreposicao.txt', 'RM', [1], None),
        )
        for nome, algoritmo, ids, tick in casos:
            with self.subTest(arquivo=nome):
                estado, lido, avisos = parser.carregar_configuracao(PASTA / nome)
                self.assertEqual((lido, [t.id for t in estado.tarefas]), (algoritmo, ids))
                self.assertEqual(avisos, [])
                recusas = {'rm-perda-prazo.txt': 'RM.*teto', 'sobreposicao.txt': 'duração.*período'}
                if nome in recusas:
                    with self.assertRaisesRegex(ValueError, recusas[nome]):
                        Simulacao(estado, lido)
                    continue
                simulacao = Simulacao(estado, lido)
                final = simulacao.executar_completa()
                self.assertTrue(simulacao.concluida)
                self.assertTrue(all(t.instancias_concluidas == 10 for t in final.tarefas if t.periodo > 0))
                if tick is not None:
                    self.assertEqual(final.tick, tick)


if __name__ == '__main__':
    unittest.main()
