"""Testes dos carregadores de configuração, sem interface gráfica."""
import tempfile
import unittest
from pathlib import Path

from engine import Simulacao
from models import TCB
import parser


PASTA = Path(__file__).resolve().parent


class TestConfigTexto(unittest.TestCase):
    def carregar(self, texto, carregador='carregar_configuracao_b'):
        with tempfile.TemporaryDirectory(dir=PASTA) as pasta:
            caminho = Path(pasta) / 'entrada.txt'
            caminho.write_text(texto, encoding='utf-8')
            return getattr(parser, carregador)(caminho)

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

    def test_a_continua_ignorando_lista_e_rejeitando_periodo_negativo(self):
        estado, _, avisos = self.carregar(
            'RM;0;1\n1;2DD4BF;0;1;5;5;texto\n2;60A5FA;0;1;0;0;texto\n',
            'carregar_configuracao',
        )
        self.assertEqual([t.id for t in estado.tarefas], [1])
        self.assertEqual(len(avisos), 1)
        self.assertIn('aperiódica ignorada', avisos[0])
        with self.assertRaisesRegex(ValueError, r'Linha 2: periodo.*maior ou igual a 0'):
            self.carregar('RM;0;1\n1;2DD4BF;0;1;-5;5;0,5\n', 'carregar_configuracao')

    def test_tcb_mantem_construtor_de_seis_argumentos(self):
        primeira = TCB(1, '#2DD4BF', 0, 1, 5, 5)
        segunda = TCB(2, '#60A5FA', 0, 1, 5, 5)
        self.assertEqual(primeira.instantes_relativos, [])
        self.assertEqual(primeira.ocorrencias_pendentes, [])
        self.assertIsNot(primeira.instantes_relativos, segunda.instantes_relativos)


class TestConfiguracoesIncluidas(unittest.TestCase):
    def test_b_exemplo_edf_preserva_aperiodica_sem_executar(self):
        estado, algoritmo, avisos = parser.carregar_configuracao_b(PASTA / 'exemplo_edf.txt')
        self.assertEqual((estado.tick, algoritmo, avisos), (0, 'EDF', []))
        self.assertEqual([t.id for t in estado.tarefas], [1, 2, 3, 5])
        aperiodica = estado.tarefas[-1]
        self.assertEqual((aperiodica.periodo, aperiodica.prazo), (0, 0))
        self.assertEqual(aperiodica.instantes_relativos, [])
        self.assertEqual(aperiodica.ocorrencias_pendentes, [])

    def test_regressao_a_cinco_arquivos(self):
        casos = (
            ('configuracao.txt', 'RM', [1, 2, 3], 185),
            ('exemplo_edf.txt', 'EDF', [1, 2, 3], 94),
            ('rm-perda-prazo.txt', 'RM', [1, 2], None),
            ('edf-prazos.txt', 'EDF', [1, 2], None),
            ('sobreposicao.txt', 'RM', [1], 50),
        )
        for nome, algoritmo, ids, tick in casos:
            with self.subTest(arquivo=nome):
                estado, lido, avisos = parser.carregar_configuracao(PASTA / nome)
                self.assertEqual((lido, [t.id for t in estado.tarefas]), (algoritmo, ids))
                if nome == 'exemplo_edf.txt':
                    self.assertEqual(avisos, ["Linha 6: tarefa 5 aperiódica ignorada no Projeto A."])
                else:
                    self.assertEqual(avisos, [])
                simulacao = Simulacao(estado, lido)
                final = simulacao.executar_completa()
                self.assertTrue(simulacao.concluida)
                self.assertEqual([t.instancias_concluidas for t in final.tarefas], [10] * len(ids))
                if tick is not None:
                    self.assertEqual(final.tick, tick)


if __name__ == '__main__':
    unittest.main()
