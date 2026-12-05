"""Testes das chegadas do Projeto B sem executar o despacho da simulação."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chegadas_b import registrar_chegadas_b
from parser import carregar_configuracao_b


class TestChegadasB(unittest.TestCase):
    def carregar(self, tarefas):
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as pasta:
            caminho = Path(pasta) / 'entrada.txt'
            caminho.write_text('EDF;0;1\n' + tarefas, encoding='utf-8')
            estado, _, _ = carregar_configuracao_b(caminho)
        return estado

    def observar_fila(self, estado):
        return [(r.id_tarefa, r.ativacao, r.prazo_absoluto)
                for r in estado.fila_requisicoes]

    def test_registra_so_chegadas_do_tick_com_identidade_e_prazo(self):
        estado = self.carregar(
            'sem-prazo;2DD4BF;7;1;0;0;\n'
            'com-prazo;60A5FA;7;1;0;4;\n'
            '3;C084FC;7;1;-2;3;0,2,6\n'
            '4;F97316;7;1;-2;5;2\n'
            '5;FACC15;7;1;2;2;\n'
        )
        esperadas = {
            7: [('sem-prazo', 7, None), ('com-prazo', 7, 11), (3, 7, 10)],
            9: [(3, 9, 12), (4, 9, 14)],
            13: [(3, 13, 16)],
        }
        acumuladas = []
        for tick in range(16):
            with self.subTest(tick=tick):
                estado.tick = tick
                registrar_chegadas_b(estado)
                fila = self.observar_fila(estado)
                self.assertEqual(fila[:len(acumuladas)], acumuladas)
                self.assertCountEqual(fila[len(acumuladas):], esperadas.get(tick, []))
                acumuladas = fila

    def test_registra_cem_offsets_sem_repor_chegadas_atrasadas(self):
        offsets = range(0, 500, 5)
        lista = ','.join(map(str, offsets))
        estado = self.carregar(f'1;2DD4BF;4;1;-5;3;{lista}\n')
        for tick in range(505):
            estado.tick = tick
            registrar_chegadas_b(estado)
        self.assertEqual(self.observar_fila(estado), [(1, 4 + x, 7 + x) for x in offsets])
        outro = self.carregar(f'1;2DD4BF;4;1;-5;3;{lista}\n')
        outro.tick = 14
        registrar_chegadas_b(outro)
        self.assertEqual(self.observar_fila(outro), [(1, 14, 17)])

    def test_repetir_tick_nao_duplica_nem_recoloca_requisicao_retirada(self):
        estado = self.carregar('1;2DD4BF;5;1;-2;4;0,2\n')
        estado.tick = 5
        registrar_chegadas_b(estado)
        registrar_chegadas_b(estado)
        self.assertEqual(self.observar_fila(estado), [(1, 5, 9)])
        estado.fila_requisicoes.pop(0)
        registrar_chegadas_b(estado)
        self.assertEqual(self.observar_fila(estado), [])
        estado.tick = 7
        registrar_chegadas_b(estado)
        self.assertEqual(self.observar_fila(estado), [(1, 7, 11)])

    def test_fila_e_marcador_acompanham_snapshot_sem_vazar(self):
        estado = self.carregar('1;2DD4BF;5;1;-2;4;0,2\n')
        estado.tick = 5
        copia = deepcopy(estado)
        registrar_chegadas_b(copia)
        self.assertEqual(self.observar_fila(estado), [])
        registrar_chegadas_b(estado)
        self.assertEqual(self.observar_fila(estado), [(1, 5, 9)])
        sucessor = deepcopy(copia)
        sucessor.fila_requisicoes.clear()
        registrar_chegadas_b(sucessor)
        self.assertEqual(self.observar_fila(sucessor), [])
        sucessor.tick = 7
        registrar_chegadas_b(sucessor)
        self.assertEqual(self.observar_fila(sucessor), [(1, 7, 11)])
        self.assertEqual(self.observar_fila(copia), [(1, 5, 9)])
        self.assertEqual(copia.tick, 5)
