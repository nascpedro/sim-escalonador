"""Admissão B pelo motor, incluindo arquivo e intervenções com replay."""
from io import StringIO
from math import isqrt
import pickle
import random
import sys
import unittest
from unittest.mock import patch

from engine import Simulacao
from parser import carregar_configuracao, carregar_configuracao_b
from test_motor_b import eventos, simular, tarefa


CENARIO_PROFESSOR = ('EDF;2;{}\n'
    't01;0000FF;0;12;35;35;\nt02;00FF00;0;09;45;45;\n'
    't03;FF0000;0;13;65;65;\nt04;000055;0;10;85;85;\nt05;005500;0;15;95;95;\n')
PERIODO_GRANDE = 10**2200


def usar_limite_decimal_padrao(teste):
    teste.addCleanup(sys.set_int_max_str_digits, sys.get_int_max_str_digits())
    sys.set_int_max_str_digits(4300)


class TestCargaInicial(unittest.TestCase):
    def test_cenario_edf_do_professor_em_uma_e_duas_cpus(self):
        for cpus in (1, 2):
            with self.subTest(cpus=cpus), patch('parser.open', create=True,
                    return_value=StringIO(CENARIO_PROFESSOR.format(cpus))):
                estado, algoritmo, avisos = carregar_configuracao_b('entrada.txt')
                self.assertEqual(avisos, [])
                if cpus == 1:
                    with self.assertRaisesRegex(ValueError, r'EDF.*11513/11305.*teto.*1 CPU'):
                        Simulacao(estado, algoritmo, projeto_b=True)
                    self.assertIsNone(estado.algoritmo)
                else:
                    sim = Simulacao(estado, algoritmo, projeto_b=True)
                    self.assertEqual([t.instancias_concluidas for t in sim.executar_completa().tarefas], [10] * 5)
                    self.assertTrue(sim.concluida)

    def test_regra_continua_exclusiva_do_b(self):
        with patch('parser.open', create=True, return_value=StringIO(CENARIO_PROFESSOR.format(1))):
            estado, algoritmo, _ = carregar_configuracao('entrada.txt')
        self.assertIs(Simulacao(estado, algoritmo).estado_atual, estado)

    def test_rm_conta_fluxos_com_reserva_e_edf_aceita_igualdade(self):
        tarefas = (tarefa('p', 0, 3, 5, 5), tarefa('ps1', 0, 2, 5, 5),
                   tarefa('bs1', 0, 99, 1, 1), tarefa('a', 0, 10, 0, 0),
                   tarefa('e', 0, 2, -1, 2, [0, 1]))
        simular(*tarefas)
        with self.assertRaisesRegex(ValueError, r'RM.*0\.828427.*n=2'):
            simular(*tarefas, algoritmo='RM')
        simular(*tarefas, algoritmo='RM', cpus=2)
        simular(tarefa('a', 0, 2, 0, 0), algoritmo='RM')
        simular(tarefa('p', 0, 2, 2, 2), algoritmo='RM')

    def test_edf_nao_arredonda_sobrecarga_para_igualdade(self):
        periodo = 10**30
        with self.assertRaisesRegex(ValueError, 'EDF.*teto'):
            simular(tarefa('p', 0, periodo, periodo, periodo), tarefa('q', 0, 1, periodo, periodo))

    def test_carga_inicial_diagnostica_fracao_maior_que_o_limite_decimal(self):
        usar_limite_decimal_padrao(self)
        p = PERIODO_GRANDE
        registros = f'p;111111;0;{p - 1};{p};{p};\nq;222222;0;2;{p + 1};{p + 1};\n'
        for algoritmo in ('EDF', 'RM'):
            for cpus in (1, 2):
                with self.subTest(algoritmo=algoritmo, cpus=cpus), patch('parser.open', create=True,
                        return_value=StringIO(f'{algoritmo};0;{cpus}\n' + registros)):
                    estado, _, avisos = carregar_configuracao_b('entrada.txt')
                    self.assertEqual(avisos, [])
                    if cpus == 1:
                        antes = pickle.dumps(estado)
                        mensagem = rf'Admissão {algoritmo}: utilização .*excede o teto.*1 CPU'
                        with self.assertRaisesRegex(ValueError, mensagem):
                            Simulacao(estado, algoritmo, projeto_b=True)
                        self.assertEqual(pickle.dumps(estado), antes)
                    else:
                        self.assertIs(Simulacao(estado, algoritmo, projeto_b=True).estado_atual, estado)

    def test_rm_distingue_fracoes_adjacentes_ao_teto_irracional(self):
        periodo = 10**49
        # Para dois fluxos idênticos, o limite exato é (m*P + C)² <= 2*(m*P)².
        for cpus in (1, 2):
            with self.subTest(cpus=cpus):
                base = cpus * periodo
                aceita = isqrt(2 * base**2) - base
                rejeita = aceita + 1
                if cpus == 1:
                    self.assertEqual(rejeita, 4142135623730950488016887242096980785696718753770)
                simular(tarefa('p', 0, aceita, periodo, periodo),
                        tarefa('q', 0, aceita, periodo, periodo), algoritmo='RM', cpus=cpus)
                with self.assertRaisesRegex(ValueError, rf'RM.*teto.*{cpus} CPU.*n=2'):
                    simular(tarefa('p', 0, rejeita, periodo, periodo),
                            tarefa('q', 0, rejeita, periodo, periodo), algoritmo='RM', cpus=cpus)

    def test_inviabilidades_individuais_nao_somem_com_mais_cpus(self):
        casos = (
            (tarefa('p', 0, 3, 2, 4), 'p.*duração.*período'),
            (tarefa('p', 0, 3, 4, 2), 'p.*duração.*prazo'),
            (tarefa('a', 0, 3, 0, 2), 'a.*duração.*prazo'),
            (tarefa('e', 0, 3, -2, 2, [0]), 'e.*duração.*prazo'),
            (tarefa('ss1', 0, 5, 2, 2), 'ss1.*capacidade.*2 CPUs'),
        )
        for registro, mensagem in casos:
            with self.subTest(id=registro.id), self.assertRaisesRegex(ValueError, mensagem):
                simular(tarefa('bs1', 0, 1, 1, 1), registro, cpus=2)
        with self.assertRaisesRegex(ValueError, 'CPU'):
            simular(tarefa('a', 0, 1, 0, 0), cpus=0)
        # Uma reserva compartilhada pode consumir mais que uma CPU por período.
        simular(tarefa('ss1', 0, 3, 2, 2), cpus=2)


class TestIntervencaoTransacional(unittest.TestCase):
    def sem_alteracao(self, sim, mensagem, operacao, *args, **kwargs):
        historico = sim.historico
        snapshots = tuple(historico)
        antes = pickle.dumps(historico)
        sorteio = random.getstate()
        instante = sim.instante_atual
        with self.assertRaisesRegex(ValueError, mensagem):
            operacao(*args, **kwargs)
        self.assertEqual(sim.instante_atual, instante)
        self.assertIs(sim.historico, historico)
        self.assertEqual(tuple(historico), snapshots)
        self.assertEqual(pickle.dumps(historico), antes)
        self.assertEqual(random.getstate(), sorteio)

    def test_rejeicoes_preservam_futuro_fila_atendimentos_e_orcamento(self):
        sim = simular(tarefa('ss1', 0, 2, 3, 3), tarefa('p', 0, 2, 3, 2),
                      tarefa('a', 0, 3, 0, 0), tarefa('e', 0, 2, -3, 4, [0, 3]),
                      tarefa('fila', 0, 1, 0, 0), cpus=2)
        sim.avancar(4)
        futuro = sim.estado_atual
        sim.retroceder(3)
        self.assertTrue(sim.estado_atual.fila_requisicoes)
        self.assertTrue(sim.estado_atual.atendimentos_b)
        self.assertEqual(sim.estado_atual.orcamentos_b['ss1'].reposicoes, {3: 1})
        self.sem_alteracao(sim, 'EDF.*teto', sim.configurar_sistema, 'EDF', 1, 1)
        self.sem_alteracao(sim, 'RM.*teto', sim.configurar_sistema, 'RM', 1, 1)
        self.sem_alteracao(sim, 'EDF.*teto', sim.adicionar_tarefa, 'p2', '555555', 1, 3, 3, 3)
        self.sem_alteracao(sim, 'duração.*prazo', sim.adicionar_tarefa, 'a2', '555555', 1, 3, 0, 2)
        self.sem_alteracao(sim, 'intervalo mínimo de 3', sim.adicionar_tarefa,
                           'e2', '555555', 1, 1, -3, 1, instantes_relativos=[0, 2])
        self.sem_alteracao(sim, 'EDF.*teto', sim.adicionar_tarefa, 'ds1', '555555', 1, 3, 3, 3)
        self.sem_alteracao(sim, 'duração.*prazo', sim.modificar_tarefa_em_execucao, 'p', prazo=1)
        sim.avancar(3)
        self.assertIs(sim.estado_atual, futuro)

    def test_inclusao_com_fracao_grande_da_motivo_e_preserva_o_futuro(self):
        usar_limite_decimal_padrao(self)
        p = PERIODO_GRANDE
        sim = simular(tarefa('p', 0, p - 1, p, p))
        sim.avancar(4)
        futuro = sim.estado_atual
        sim.retroceder(3)
        self.sem_alteracao(sim, 'Admissão EDF: utilização .*excede o teto.*1 CPU',
                           sim.adicionar_tarefa, 'q', '222222', 1, 2, p + 1, p + 1)
        sim.avancar(3)
        self.assertIs(sim.estado_atual, futuro)

    def test_lista_de_ativacoes_em_registro_periodico_recusada_nas_duas_origens(self):
        sim = simular(tarefa('p', 0, 1, 9, 9))
        sim.avancar(4)
        futuro = sim.estado_atual
        sim.retroceder(3)
        for id_ in ('p2', 'bs1', 'ps1', 'ds1', 'ss1'):
            with self.subTest(id=id_):
                self.sem_alteracao(sim, 'não é esporádica.*lista de ativações vazia',
                                   sim.adicionar_tarefa, id_, '111111', 1, 1, 5, 5,
                                   instantes_relativos=[0, 5])
                texto = f'EDF;0;1\np;123456;0;1;9;9;\n\n{id_};111111;1;1;5;5;0,5\n'
                with patch('parser.open', create=True, return_value=StringIO(texto)):
                    with self.assertRaisesRegex(ValueError, r'Linha 4: .*esporádica.*lista.*vazia'):
                        carregar_configuracao_b('entrada.txt')
                with patch('parser.open', create=True, return_value=StringIO(texto)):
                    estado, _, avisos = carregar_configuracao('entrada.txt')
                    self.assertEqual(avisos, [])
                    self.assertEqual(estado.tarefas[-1].instantes_relativos, [])
        sim.avancar(3)
        self.assertIs(sim.estado_atual, futuro)

    def test_edicao_e_troca_de_algoritmo_reavaliam_teto(self):
        sim = simular(tarefa('p', 0, 2, 5, 5), tarefa('q', 0, 5, 10, 10))
        sim.avancar(4)
        sim.retroceder(3)
        self.sem_alteracao(sim, 'RM.*teto', sim.configurar_sistema, 'RM', 0, 1)
        self.sem_alteracao(sim, 'EDF.*teto', sim.modificar_tarefa_em_execucao, 'p', duracao=3)
        self.sem_alteracao(sim, 'EDF.*teto', sim.modificar_tarefa_em_execucao, 'q', periodo=8)
        anterior = sim.estado_atual
        self.assertTrue(sim.configurar_sistema('RM', 0, 2))
        self.assertEqual(len(sim.historico), 2)
        self.assertEqual(anterior.algoritmo, 'EDF')
        self.assertEqual(sim.algoritmo, 'RM')
        sim.avancar(3)
        sim.retroceder(3)
        sim.modificar_tarefa_em_execucao('p', duracao=3, prazo=4)
        self.assertEqual(len(sim.historico), 2)
        p = sim.estado_atual.tarefas[0]
        self.assertEqual((p.duracao, p.prazo_absoluto, p.tempo_exec_instancia), (3, 4, 1))

    def test_inclusoes_dos_tipos_recalculam_so_o_futuro(self):
        sim = simular(tarefa('p', 0, 1, 9, 9))
        sim.avancar(4)
        inicio, substituido, *_ = sim.historico
        sim.retroceder(3)
        for id_, cor, periodo, prazo, offsets in (
            ('p2', '111111', 9, 4, []), ('bs1', '222222', 1, 1, []),
            ('ps1', '333333', 9, 9, []), ('ds1', '444444', 9, 9, []),
            ('ss1', '555555', 9, 9, []), ('a', '666666', 0, 0, []),
            ('e', '777777', -2, 4, [0, 2]),
        ):
            sim.adicionar_tarefa(id_, cor, 1, 1, periodo, prazo, instantes_relativos=offsets)
            self.assertEqual(len(sim.historico), 2)
            self.assertIs(sim.historico[0], inicio)
            self.assertEqual(sim.estado_atual.eventos[-1]['id_tarefa'], id_)
        self.assertEqual([t.id for t in substituido.tarefas], ['p'])
        final = sim.executar_completa()
        self.assertEqual(final.conclusoes_b, {'a': 1, 'e': 2})
        self.assertEqual([e['tick'] for e in eventos(sim, 'ativacao') if e['id_tarefa'] == 'e'], [1, 3])

    def test_primeiro_servidor_nao_orfana_pedido_direto_ja_vinculado(self):
        sim = simular(tarefa('a', 0, 2, 0, 0))
        sim.avancar(2)
        sim.retroceder()
        self.sem_alteracao(sim, 'servidor.*atendimento direto', sim.adicionar_tarefa,
                           'bs1', '111111', 1, 1, 1, 1)
        sim.avancar()
        sim.adicionar_tarefa('bs1', '111111', 2, 1, 1, 1)
        self.assertEqual(sim.estado_atual.conclusoes_b, {'a': 1})

    def test_esporadica_runtime_exige_servidor_e_prazo(self):
        sim = simular(tarefa('a', 0, 1, 0, 0))
        self.sem_alteracao(sim, 'esporádica.*sem servidor', sim.adicionar_tarefa,
                           'e', '111111', 0, 1, -3, 1, instantes_relativos=[0])
        sim.adicionar_tarefa('bs1', '222222', 0, 1, 1, 1)
        self.sem_alteracao(sim, 'prazo.*maior ou igual a 1', sim.adicionar_tarefa,
                           'e', '111111', 0, 1, -3, 0, instantes_relativos=[0])

    def test_finalizacao_libera_taxa_mas_nao_precisa_de_folga_para_melhor_esforco(self):
        sim = simular(tarefa('p', 0, 1, 1, 1))
        self.sem_alteracao(sim, 'EDF.*teto', sim.adicionar_tarefa, 'p2', '111111', 0, 1, 1, 1)
        sim.adicionar_tarefa('a', '222222', 0, 1, 0, 0)
        sim.avancar(10)
        self.assertFalse(sim.estado_atual.conclusoes_b)
        sim.adicionar_tarefa('p2', '111111', 11, 1, 1, 1)
        self.assertEqual(sim.executar_completa().conclusoes_b, {'a': 1})
        self.assertEqual([(e['tick'], e['id_servidor']) for e in eventos(sim, 'conclusao')], [(11, None)])
