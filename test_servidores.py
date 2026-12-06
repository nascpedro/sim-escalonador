"""Políticas com orçamento verificadas no ciclo real do motor B."""
from io import StringIO
import unittest
from unittest.mock import patch

from engine import Simulacao
from models import EstadoTarefa
from parser import carregar_configuracao_b
from test_motor import eventos, execucoes, simular, tarefa


class TestJanelas(unittest.TestCase):
    def test_ps_e_ds_nas_figuras_215_e_216_com_ticks_inteiros(self):
        for servidor, tick_d in (('ps01', 15), ('ds01', 12)):
            with self.subTest(servidor=servidor):
                tarefas = (tarefa('a', 0, 4, 10, 10), tarefa('b', 0, 8, 20, 20),
                           tarefa(servidor, 0, 1, 5, 5), tarefa('c', 5, 1, 0, 0),
                           tarefa('d', 12, 1, 0, 0))
                with self.assertRaisesRegex(ValueError, 'RM.*teto.*n=3'):
                    simular(*tarefas, algoritmo='RM')
                # Preserve o diagrama: o critério conservador recusa U=1 no RM.
                with patch('engine.validar_admissao'):
                    sim = simular(*tarefas, algoritmo='RM')
                sim.avancar(17)
                self.assertEqual(execucoes(sim), [(5, 'c', servidor, 0), (tick_d, 'd', servidor, 0)])

    def test_ps_perde_sobra_quando_fila_se_esvazia_no_meio_da_janela(self):
        sim = simular(tarefa('ps01', 2, 3, 5, 5), tarefa('a', 2, 1, 0, 1),
                      tarefa('b', 3, 4, 0, 0))
        final = sim.executar_completa()
        self.assertEqual([t for t, _, _, _ in execucoes(sim)], [2, 7, 8, 9, 12])
        self.assertEqual(final.tick, 13)
        self.assertEqual(final.conclusoes_b, {'a': 1, 'b': 1})
        self.assertEqual(eventos(sim, 'perda_prazo'), [])

    def test_ds_mantem_sobra_e_recomeca_na_fronteira_sem_acumular(self):
        sim = simular(tarefa('ds01', 2, 2, 5, 5), tarefa('a', 5, 1, 0, 0),
                      tarefa('b', 6, 4, 0, 0))
        final = sim.executar_completa()
        self.assertEqual([t for t, _, _, _ in execucoes(sim)], [5, 6, 7, 8, 12])
        self.assertEqual(final.tick, 13)
        self.assertEqual(final.conclusoes_b, {'a': 1, 'b': 1})

    def test_ps_com_pedido_na_fronteira_aguarda_periodica_mais_prioritaria(self):
        sim = simular(tarefa('ps01', 1, 2, 5, 5), tarefa('p', 1, 1, 3, 3),
                      tarefa('a', 1, 2, 0, 0), algoritmo='RM')
        sim.avancar(4)
        self.assertEqual(execucoes(sim), [(2, 'a', 'ps01', 0), (3, 'a', 'ps01', 0)])

    def test_ps_e_ds_limitam_o_total_das_cpus_ao_saldo_da_janela(self):
        for servidor in ('ps01', 'ds01'):
            with self.subTest(servidor=servidor):
                sim = simular(tarefa(servidor, 0, 3, 5, 5), tarefa('a', 0, 3, 0, 0),
                              tarefa('b', 0, 3, 0, 0), cpus=2)
                final = sim.executar_completa()
                self.assertEqual(execucoes(sim), [(0, 'a', servidor, 0), (0, 'b', servidor, 1),
                    (1, 'a', servidor, 0), (5, 'a', servidor, 0), (5, 'b', servidor, 1),
                    (6, 'b', servidor, 0)])
                self.assertEqual([s.orcamentos_b[servidor].saldo for s in sim.historico[1:]],
                                 [1, 0, 0, 0, 0, 1, 0])
                self.assertEqual((final.tick, final.conclusoes_b), (7, {'a': 1, 'b': 1}))


class TestSporadicServer(unittest.TestCase):
    def test_intervalo_comeca_antes_do_pedido_e_renova_sob_carga_continua(self):
        sim = simular(tarefa('p', 0, 1, 3, 3), tarefa('ss01', 0, 2, 6, 6),
                      tarefa('q', 1, 8, 0, 0), algoritmo='RM')
        sim.avancar(7)
        self.assertEqual(sim.historico[2].orcamentos_b['ss01'].reposicoes, {6: 1})
        self.assertEqual(sim.historico[7].orcamentos_b['ss01'].saldo, 2)

        # Com C=P, a servidora pode ocupar a CPU em ambos os lados da reposição.
        sim = simular(tarefa('ss01', 0, 2, 2, 2), tarefa('q', 0, 6, 0, 0))
        final = sim.executar_completa()
        self.assertEqual([t for t, _, _, _ in execucoes(sim)], list(range(6)))
        self.assertEqual(final.orcamentos_b['ss01'].reposicoes, {6: 2})

    def test_figura_217_preempcao_preserva_intervalo_ativo(self):
        # Um tick representa meia unidade. A figura excede o teto suficiente do RM.
        with patch('engine.validar_admissao'):
            sim = simular(tarefa('a', 0, 2, 10, 10), tarefa('b', 0, 12, 28, 28),
                          tarefa('ss01', 0, 5, 20, 20), tarefa('c', 9, 2, 0, 0),
                          tarefa('d', 16, 2, 0, 0), algoritmo='RM')
        sim.avancar(37)
        self.assertEqual([(t, pedido) for t, pedido, _, _ in execucoes(sim)],
                         [(9, 'c'), (12, 'c'), (16, 'd'), (17, 'd')])
        self.assertEqual(sim.historico[18].orcamentos_b['ss01'].reposicoes, {29: 2, 36: 2})
        self.assertEqual([sim.historico[t].orcamentos_b['ss01'].saldo for t in (29, 30, 36, 37)],
                         [1, 3, 3, 5])

    def test_orcamento_global_reposto_por_intervalo_ativo(self):
        sim = simular(tarefa('ss01', 0, 5, 10, 10), tarefa('a', 5, 4, 0, 0),
                      tarefa('b', 5, 4, 0, 0), tarefa('futura', 18, 1, 0, 0), cpus=2)
        sim.avancar(8)
        antes = sim.estado_atual.orcamentos_b['ss01']
        self.assertEqual((antes.saldo, antes.reposicoes), (0, {15: 5}))
        sim.avancar(7)
        esperando = sim.estado_atual.orcamentos_b['ss01']
        self.assertEqual((esperando.saldo, esperando.reposicoes), (0, antes.reposicoes))
        self.assertFalse(esperando.executou)
        sim.avancar()
        em16 = sim.estado_atual.orcamentos_b['ss01']
        self.assertEqual((em16.saldo, em16.reposicoes), (3, {25: 2}))
        sim.avancar()
        em17 = sim.estado_atual.orcamentos_b['ss01']
        self.assertEqual((em17.saldo, em17.reposicoes), (2, {25: 3}))
        sim.avancar()
        em18 = sim.estado_atual.orcamentos_b['ss01']
        self.assertEqual((em18.saldo, em18.reposicoes), (2, {25: 3}))
        final = sim.executar_completa()
        self.assertEqual(execucoes(sim), [(5, 'a', 'ss01', 0), (5, 'b', 'ss01', 1),
            (6, 'a', 'ss01', 0), (6, 'b', 'ss01', 1), (7, 'a', 'ss01', 0),
            (15, 'a', 'ss01', 0), (15, 'b', 'ss01', 1), (16, 'b', 'ss01', 0),
            (18, 'futura', 'ss01', 0)])
        self.assertEqual((final.tick, final.conclusoes_b), (19, {'a': 1, 'b': 1, 'futura': 1}))
        self.assertEqual((antes.saldo, antes.reposicoes), (0, {15: 5}))
        for estado in sim.historico[1:]:
            orcamento = estado.orcamentos_b['ss01']
            self.assertGreaterEqual(orcamento.saldo, 0)
            self.assertEqual(orcamento.saldo + sum(orcamento.reposicoes.values()), 5)
        sim.retroceder(final.tick - 8)
        self.assertIs(sim.estado_atual.orcamentos_b['ss01'], antes)
        self.assertIs(sim.executar_completa(), final)

    def test_dois_ss_com_orcamentos_proprios_e_bs_nao_rouba_reservas(self):
        sim = simular(tarefa('ss01', 0, 1, 4, 9), tarefa('ss02', 0, 2, 6, 9),
                      tarefa('bs01', 0, 1, 1, 1), tarefa('a', 0, 2, 0, 0),
                      tarefa('b', 0, 2, 0, 0), tarefa('c', 0, 2, -4, 7, [0]),
                      algoritmo='RM', cpus=3)
        final = sim.executar_completa()
        self.assertEqual(execucoes(sim), [(0, 'c', 'ss01', 0), (0, 'a', 'ss02', 1),
            (0, 'b', 'ss02', 2), (4, 'c', 'ss01', 0), (6, 'a', 'ss02', 0), (6, 'b', 'ss02', 1)])
        self.assertEqual(final.tick, 7)
        self.assertEqual(final.conclusoes_b, {'c': 1, 'a': 1, 'b': 1})
        self.assertEqual([(final.orcamentos_b[id_].saldo, final.orcamentos_b[id_].reposicoes)
                          for id_ in ('ss01', 'ss02')], [(0, {8: 1}), (0, {12: 2})])
        self.assertEqual(eventos(sim, 'perda_prazo'), [])


class TestIntegracaoServidores(unittest.TestCase):
    def test_edf_da_cpu_independe_do_edf_e_fifo_dos_pedidos(self):
        sim = simular(tarefa('ds01', 0, 4, 5, 4), tarefa('p', 0, 2, 20, 2),
                      tarefa('p2', 5, 1, 20, 3), tarefa('z', 0, 1, 0, 0),
                      tarefa('a', 0, 1, 0, 0), tarefa('finita', 0, 1, 0, 4),
                      tarefa('urgente', 0, 1, 0, 2))
        sim.avancar(7)
        todos = [e for s in sim.historico for e in s.eventos]
        self.assertEqual([(e['tick'], e['id_tarefa']) for e in todos if e['tipo'] == 'execucao'],
                         [(0, 'p'), (1, 'p'), (2, 'urgente'), (3, 'finita'), (4, 'z'), (5, 'p2'), (6, 'a')])
        self.assertEqual([(e['tick'], e['id_tarefa']) for e in todos if e['tipo'] == 'perda_prazo'],
                         [(2, 'urgente')])

    def test_sorteio_da_cpu_registra_id_do_servidor_e_replay_nao_ressorteia(self):
        sim = simular(tarefa('ds01', 0, 1, 5, 5), tarefa('p', 0, 1, 5, 5), tarefa('q', 0, 1, 0, 0))
        with patch('scheduler.random.shuffle', side_effect=lambda candidatas: candidatas.reverse()) as sorteio:
            sim.avancar()
            primeiro = sim.estado_atual
            self.assertEqual(execucoes(sim), [(0, 'q', 'ds01', 0)])
            registro, = [e for e in primeiro.eventos if e['tipo'] == 'sorteio']
            self.assertEqual((registro['ordem'], registro['selecionadas']), (['ds01', 'p'], ['ds01']))
            sim.retroceder()
            sim.avancar()
            self.assertIs(sim.estado_atual, primeiro)
            sorteio.assert_called_once()

    def test_preempcao_replay_e_intervencoes_preservam_saldo_e_vinculo(self):
        sim = simular(tarefa('ss01', 0, 3, 20, 5), tarefa('p', 0, 2, 3, 3),
                      tarefa('q', 0, 3, 0, 0), tarefa('r', 1, 3, 0, 0), algoritmo='RM', cpus=2)
        sim.avancar(4)
        self.assertEqual(execucoes(sim), [(0, 'q', 'ss01', 1), (1, 'q', 'ss01', 1), (2, 'q', 'ss01', 0)])
        sim.retroceder(3)
        origem = sim.estado_atual
        self.assertTrue(sim.configurar_sistema('RM', 0, 1))
        self.assertEqual(len(sim.historico), 2)
        reduzido = sim.estado_atual
        atendimento, = reduzido.atendimentos_b.values()
        self.assertEqual((atendimento.executado, atendimento.id_cpu, atendimento.id_servidor), (1, None, 'ss01'))
        self.assertEqual(next(iter(origem.atendimentos_b.values())).id_cpu, 1)
        self.assertEqual(reduzido.orcamentos_b, origem.orcamentos_b)
        sim.avancar(3)
        self.assertEqual(execucoes(sim), [(0, 'q', 'ss01', 1), (2, 'q', 'ss01', 0)])
        self.assertEqual([(e['tick'], e['id_tarefa'], e['id_servidor'])
                          for e in eventos(sim, 'preempcao')], [(3, 'q', 'ss01')])
        futuro = sim.estado_atual
        sim.retroceder(1)
        anterior = sim.estado_atual
        sim.avancar()
        self.assertIs(sim.estado_atual, futuro)
        sim.retroceder()
        with self.assertRaisesRegex(ValueError, 'não é suportado'):
            sim.remover_tarefa('ss01')
        self.assertEqual(len(sim.historico), 5)
        sim.modificar_tarefa_em_execucao('p', estado_tarefa=EstadoTarefa.SUSPENSA)
        self.assertEqual(len(sim.historico), 4)
        self.assertIsNot(sim.estado_atual, anterior)
        self.assertEqual(anterior.tarefas[1].estado_tarefa, EstadoTarefa.AGUARDANDO)
        self.assertEqual(sim.estado_atual.orcamentos_b, anterior.orcamentos_b)
        self.assertEqual(anterior.orcamentos_b['ss01'].reposicoes, {20: 2})
        self.assertEqual(next(iter(anterior.atendimentos_b.values())).id_cpu, 0)

    def test_parser_b_aceita_servidores_e_motor_termina_sem_ativacao_artificial(self):
        texto = ('EDF;0;2\nBS01;111111;8;1;9;9\nPs01;222222;0;1;9;9\n'
                 'dS01;333333;0;1;8;8\nsS01;444444;0;1;7;7\n'
                 'a;555555;0;1;0;0\nb;666666;0;1;-9;1;0,9\n')
        with patch('parser.open', return_value=StringIO(texto), create=True):
            estado, algoritmo, avisos = carregar_configuracao_b('entrada.txt')
        self.assertEqual(avisos, [])
        self.assertEqual([t.id for t in estado.tarefas[:4]], ['bs01', 'ps01', 'ds01', 'ss01'])
        sim = Simulacao(estado, algoritmo, projeto_b=True)
        final = sim.executar_completa()
        self.assertEqual((final.tick, final.conclusoes_b), (10, {'a': 1, 'b': 2}))
        self.assertEqual([(e['tick'], e['id_tarefa'], e['id_servidor'])
                          for e in eventos(sim, 'execucao')], [(0, 'b', 'ss01'), (0, 'a', 'ds01'), (9, 'b', 'ss01')])
        self.assertEqual(eventos(sim, 'perda_prazo'), [])
        self.assertTrue(all(t.instancias_concluidas == 0 for t in final.tarefas[:4]))

    def test_parser_b_recusa_id_reservado_com_periodo_nao_positivo_na_linha(self):
        for periodo in (0, -3):
            with self.subTest(periodo=periodo):
                texto = f'EDF;0;1\n\nSS01;111111;0;1;{periodo};3\n'
                with patch('parser.open', return_value=StringIO(texto), create=True):
                    with self.assertRaisesRegex(ValueError, 'Linha 3:.*ss01.*período positivo'):
                        carregar_configuracao_b('entrada.txt')
