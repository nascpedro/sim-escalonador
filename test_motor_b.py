"""Cenários do Projeto B pelo ciclo real de Simulacao."""
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from engine import Simulacao
from models import Cpu, EstadoSimulacao, EstadoTarefa, TCB
from parser import carregar_configuracao, carregar_configuracao_b


PASTA = Path(__file__).resolve().parent


def tarefa(id_, ingresso, duracao, periodo, prazo, offsets=()):
    tcb = TCB(id_, '#123456', ingresso, duracao, periodo, prazo)
    tcb.instantes_relativos = list(offsets)
    return tcb


def simular(*tarefas, algoritmo='EDF', cpus=1):
    estado = EstadoSimulacao(0, list(tarefas), [Cpu(i) for i in range(cpus)], 0)
    return Simulacao(estado, algoritmo, projeto_b=True)


def eventos(sim, tipo):
    return [e for estado in sim.historico[:sim.instante_atual + 1]
            for e in estado.eventos if e['tipo'] == tipo and 'ativacao' in e
            and 'id_servidor' in e]


def execucoes(sim):
    return [(e['tick'], e['id_tarefa'], e['id_servidor'], e['id_cpu'])
            for e in eventos(sim, 'execucao')]


class TestParidadePeriodica(unittest.TestCase):
    def test_opt_in_b_preserva_historico_periodico_do_a(self):
        casos = ('configuracao.txt', 'edf-prazos.txt', 'rm-perda-prazo.txt', 'sobreposicao.txt')
        estado_aleatorio = random.getstate()
        self.addCleanup(random.setstate, estado_aleatorio)
        for nome in casos:
            with self.subTest(arquivo=nome):
                caminho = PASTA / nome
                estado_a, algoritmo_a, _ = carregar_configuracao(caminho)
                estado_b, algoritmo_b, _ = carregar_configuracao_b(caminho)
                sim_a = Simulacao(estado_a, algoritmo_a)
                recusas_b = {'rm-perda-prazo.txt': 'RM.*teto', 'sobreposicao.txt': 'duração.*período'}
                if nome in recusas_b:
                    with self.assertRaisesRegex(ValueError, recusas_b[nome]):
                        Simulacao(estado_b, algoritmo_b, projeto_b=True)
                    # Compare o despacho mesmo nas cargas do A que o B não admite.
                    with patch('engine.validar_admissao'):
                        sim_b = Simulacao(estado_b, algoritmo_b, projeto_b=True)
                else:
                    sim_b = Simulacao(estado_b, algoritmo_b, projeto_b=True)
                random.seed(42)
                final_a = sim_a.executar_completa()
                random.seed(42)
                final_b = sim_b.executar_completa()
                self.assertEqual(final_b.tick, final_a.tick)
                if nome == 'configuracao.txt':
                    self.assertEqual(final_b.tick, 185)
                self.assertEqual([s.eventos for s in sim_b.historico],
                                 [s.eventos for s in sim_a.historico])


class TestExecucaoDireta(unittest.TestCase):
    def test_edf_preemptivo_fila_prazos_e_replay(self):
        sim = simular(tarefa('z', 0, 2, 0, 0), tarefa('sem', 0, 1, 0, 0),
                      tarefa('urgente', 1, 2, 0, 2), tarefa('empate', 2, 2, 0, 2))
        sim.avancar()
        primeiro = sim.estado_atual
        self.assertEqual([r.id_tarefa for r in primeiro.fila_requisicoes], ['sem'])
        atendimento, = primeiro.atendimentos_b.values()
        self.assertEqual((atendimento.requisicao.id_tarefa, atendimento.executado,
                          atendimento.id_cpu), ('z', 1, 0))
        self.assertEqual(primeiro.cpus[0].id_requisicao_alocada, atendimento.requisicao)
        sim.avancar()
        self.assertEqual([r.id_tarefa for r in sim.estado_atual.fila_requisicoes], ['sem'])
        self.assertIsNone(sim.estado_atual.atendimentos_b[atendimento.requisicao].id_cpu)
        self.assertEqual(atendimento.id_cpu, 0)
        final = sim.executar_completa()
        self.assertEqual(final.tick, 7)
        self.assertEqual(final.conclusoes_b, {'z': 1, 'urgente': 1, 'empate': 1, 'sem': 1})
        self.assertEqual(execucoes(sim), [(0, 'z', None, 0), (1, 'urgente', None, 0),
            (2, 'urgente', None, 0), (3, 'empate', None, 0), (4, 'empate', None, 0),
            (5, 'z', None, 0), (6, 'sem', None, 0)])
        self.assertEqual([(e['id_tarefa'], e['tick'], e['prazo_absoluto'])
                          for e in eventos(sim, 'perda_prazo')], [('empate', 4, 4)])
        self.assertEqual([(e['id_tarefa'], e['tick']) for e in eventos(sim, 'preempcao')], [('z', 1)])
        self.assertEqual(len(eventos(sim, 'ativacao')), 4)
        self.assertEqual(len(eventos(sim, 'conclusao')), 4)
        sim.retroceder(7)
        self.assertFalse(sim.concluida)
        self.assertEqual(sim.estado_atual.fila_requisicoes, [])
        self.assertIs(sim.executar_completa(), final)
        self.assertEqual(len(eventos(sim, 'conclusao')), 4)

    def test_edf_concorre_com_periodicas_e_rebaixa_sem_prazo(self):
        sim = simular(tarefa('periodica', 0, 2, 5, 4), tarefa('sem', 0, 1, 0, 0),
                      tarefa('finita', 0, 1, 0, 1))
        sim.avancar(4)
        self.assertEqual(execucoes(sim), [(0, 'finita', None, 0), (3, 'sem', None, 0)])
        self.assertEqual([s.cpus[0].tempo_desligada for s in sim.historico], [0] * 5)
        self.assertEqual(sim.estado_atual.tarefas[0].instancias_concluidas, 1)
        self.assertEqual(eventos(sim, 'perda_prazo'), [])

    def test_rm_prioriza_periodicas_e_aplica_fifo_mesmo_com_prazos(self):
        sim = simular(tarefa('p', 1, 1, 3, 3), tarefa('z', 0, 3, 0, 0),
                      tarefa('a', 0, 1, 0, 1), algoritmo='RM')
        sim.avancar(6)
        self.assertEqual(execucoes(sim), [(0, 'z', None, 0), (2, 'z', None, 0),
                                         (3, 'z', None, 0), (5, 'a', None, 0)])
        self.assertEqual([(e['id_tarefa'], e['tick']) for e in eventos(sim, 'perda_prazo')], [('a', 1)])

    def test_exemplo_edf_usa_opt_in_e_termina_sem_repetir_aperiodica(self):
        estado, algoritmo, avisos = carregar_configuracao_b(PASTA / 'exemplo_edf.txt')
        self.assertEqual(avisos, [])
        with self.assertRaisesRegex(ValueError, 'projeto_b=True'):
            Simulacao(estado, algoritmo)
        sim = Simulacao(estado, algoritmo, projeto_b=True)
        final = sim.executar_completa()
        self.assertEqual(final.tick, 94)
        self.assertEqual(final.conclusoes_b, {5: 1})
        self.assertEqual([t.instancias_concluidas for t in final.tarefas[:3]], [10, 10, 10])
        self.assertEqual(len(eventos(sim, 'execucao')), 1)
        self.assertEqual(eventos(sim, 'perda_prazo'), [])

    def test_esporadica_sem_servidor_e_falta_de_cpu_tem_diagnostico(self):
        with self.assertRaisesRegex(ValueError, 'esporádica.*esp.*sem servidor'):
            simular(tarefa('esp', 0, 1, -2, 2, [0, 2]))
        with self.assertRaisesRegex(ValueError, 'quantidade de CPUs'):
            simular(tarefa('futura', 5, 1, 0, 0), cpus=0)
        estado = EstadoSimulacao(0, [tarefa('futura', 5, 1, 2, 2)], [], 0)
        sim = Simulacao(estado, 'EDF')
        with self.assertRaisesRegex(RuntimeError, 'nenhuma CPU'):
            sim.executar_completa()
        self.assertEqual(sim.estado_atual.tick, 0)

    def test_empate_edf_misto_sorteia_e_replay_preserva_resultado(self):
        self.addCleanup(random.setstate, random.getstate())
        vencedoras = set()
        for semente in (0, 1):
            with self.subTest(semente=semente):
                random.seed(semente)
                sim = simular(tarefa('q', 0, 1, 0, 2), tarefa('p', 0, 1, 9, 2))
                sim.avancar(2)
                primeiro, segundo = sim.historico[1:]
                sorteio, = [e for e in primeiro.eventos if e['tipo'] == 'sorteio']
                self.assertEqual(sorteio['tick'], 0)
                self.assertCountEqual(sorteio['ordem'], ['q', 'p'])
                vencedora, perdedora = sorteio['ordem']
                vencedoras.add(vencedora)
                self.assertEqual(sorteio['selecionadas'], [vencedora])
                executadas = [e['id_tarefa'] for s in (primeiro, segundo)
                              for e in s.eventos if e['tipo'] == 'execucao']
                self.assertEqual(executadas, [vencedora, perdedora])
                self.assertFalse(any(e['tipo'] == 'perda_prazo' for s in (primeiro, segundo)
                                     for e in s.eventos))

                random.seed(1 - semente)
                antes_replay = random.getstate()
                sim.retroceder(2)
                sim.avancar()
                self.assertIs(sim.estado_atual, primeiro)
                sim.avancar()
                self.assertIs(sim.estado_atual, segundo)
                self.assertEqual(random.getstate(), antes_replay)
        self.assertEqual(vencedoras, {'p', 'q'})

    def test_edf_misto_sorteia_com_periodicas_empatadas_sem_sortear_fila(self):
        self.addCleanup(random.setstate, random.getstate())
        random.seed(0)
        sim = simular(tarefa('z', 0, 1, 0, 2), tarefa('a', 0, 1, 0, 2),
                      tarefa('p', 0, 1, 9, 2), tarefa('p2', 0, 1, 9, 2), cpus=2)
        sim.avancar(2)
        primeiro = sim.historico[1]
        sorteio, = [e for e in primeiro.eventos if e['tipo'] == 'sorteio' and 'z' in e['ordem']]
        self.assertCountEqual(sorteio['ordem'], ['z', 'p', 'p2'])
        self.assertEqual(sorteio['selecionadas'], sorteio['ordem'][:2])
        self.assertCountEqual(sorteio['selecionadas'], [e['id_tarefa'] for e in primeiro.eventos
                                                       if e['tipo'] == 'execucao'])
        self.assertEqual([e['id_tarefa'] for e in eventos(sim, 'execucao')], ['z', 'a'])

    def test_identificador_reservado_no_b_continua_periodico_no_a(self):
        estado = EstadoSimulacao(0, [tarefa('bs01', 0, 1, 2, 2)], [Cpu(0)], 0)
        self.assertEqual(Simulacao(estado, 'EDF').executar_completa().tick, 19)

    def test_empate_edf_misto_mantem_quem_ja_executava(self):
        for inicial, nova in (('aperiodica', 'periodica'), ('periodica', 'aperiodica')):
            with self.subTest(inicial=inicial):
                sim = simular(tarefa(inicial, 0, 3, 9 if inicial == 'periodica' else 0, 4),
                              tarefa(nova, 1, 1, 9 if nova == 'periodica' else 0, 3))
                sim.avancar(4)
                todos = [e for estado in sim.historico for e in estado.eventos]
                self.assertEqual([(e['tick'], e['id_tarefa']) for e in todos if e['tipo'] == 'execucao'],
                                 [(0, inicial), (1, inicial), (2, inicial), (3, nova)])
                self.assertFalse(any(e['tipo'] in ('preempcao', 'perda_prazo') for e in todos))

    def test_empate_edf_misto_sem_execucao_considera_demais_criterios(self):
        for ingresso, prazo, duracao in ((1, 3, 1), (0, 4, 1)):
            with self.subTest(ingresso=ingresso, prazo=prazo):
                sim = simular(tarefa('urgente', 0, 1, 0, 1), tarefa('p', 0, 2, 9, 4),
                              tarefa('a', ingresso, duracao, 0, prazo))
                sim.avancar(2)
                self.assertEqual(execucoes(sim), [(0, 'urgente', None, 0), (1, 'a', None, 0)])


class TestBackgroundServer(unittest.TestCase):
    def test_cenario_inspirado_na_figura_214_usa_apenas_folgas(self):
        sim = simular(tarefa('a', 0, 4, 10, 10), tarefa('b', 0, 8, 20, 20),
                      tarefa('c', 5, 1, 0, 0), tarefa('d', 12, 1, 0, 0),
                      tarefa('bs01', 0, 1, 100, 100), algoritmo='RM')
        sim.avancar(18)
        self.assertEqual(execucoes(sim), [(16, 'c', 'bs01', 0), (17, 'd', 'bs01', 0)])
        self.assertEqual([e['id_tarefa'] for s in sim.historico for e in s.eventos
                          if e['tipo'] == 'execucao' and 'id_servidor' not in e],
                         ['a'] * 4 + ['b'] * 6 + ['a'] * 4 + ['b'] * 2)
        self.assertEqual([(e['tipo'], e['tick']) for s in sim.historico for e in s.eventos
                          if e.get('id_tarefa') == 'bs01'], [('chegada', 0)])
        self.assertEqual(sim.estado_atual.tarefas[-1].instancias_concluidas, 0)

    def test_ingresso_e_ativacao_sao_eventos_distintos_e_reproduziveis(self):
        sim = simular(tarefa('bs1', 1, 1, 9, 9), tarefa('esp', 2, 1, -2, 1, [5, 7]),
                      tarefa('a', 3, 1, 0, 0))

        def fluxo():
            return [(e['tipo'], e['tick'], e['id_tarefa'], e.get('id_servidor'), e.get('prazo_absoluto'))
                    for s in sim.historico[:sim.instante_atual + 1] for e in s.eventos
                    if e['tipo'] in ('chegada', 'ativacao', 'execucao', 'conclusao')]

        esperado = [('chegada', 1, 'bs1', None, None), ('chegada', 2, 'esp', None, None),
                    ('chegada', 3, 'a', None, None), ('ativacao', 3, 'a', None, None),
                    ('execucao', 3, 'a', 'bs1', None), ('conclusao', 4, 'a', 'bs1', None),
                    ('ativacao', 7, 'esp', None, 8), ('execucao', 7, 'esp', 'bs1', 8),
                    ('conclusao', 8, 'esp', 'bs1', 8), ('ativacao', 9, 'esp', None, 10),
                    ('execucao', 9, 'esp', 'bs1', 10), ('conclusao', 10, 'esp', 'bs1', 10)]
        final = sim.executar_completa()
        self.assertEqual(fluxo(), esperado)
        sim.retroceder(final.tick)
        self.assertEqual(fluxo(), [])
        self.assertIs(sim.executar_completa(), final)
        self.assertEqual(fluxo(), esperado)

    def test_bs_espera_ingresso_usa_folgas_sem_orcamento_e_retem_vinculo(self):
        sim = simular(tarefa('bs01', 2, 1, 100, 100), tarefa('bs02', 3, 1, 100, 100),
                      tarefa('p', 3, 1, 20, 20), tarefa('z', 0, 3, 0, 0),
                      tarefa('a', 0, 1, 0, 0), tarefa('longo', 0, 1, 0, 12),
                      tarefa('antes', 1, 3, 0, 4), tarefa('empate', 2, 1, 0, 3), algoritmo='RM')
        sim.avancar(12)
        self.assertEqual(execucoes(sim), [(2, 'antes', 'bs01', 0), (4, 'antes', 'bs01', 0),
            (5, 'antes', 'bs01', 0), (6, 'empate', 'bs01', 0), (7, 'longo', 'bs01', 0),
            (8, 'z', 'bs01', 0), (9, 'z', 'bs01', 0), (10, 'z', 'bs01', 0), (11, 'a', 'bs01', 0)])
        self.assertEqual([(e['id_tarefa'], e['tick'], e['id_servidor'])
                          for e in eventos(sim, 'preempcao')], [('antes', 3, 'bs01')])
        self.assertEqual([(e['id_tarefa'], e['tick'], e['id_servidor'])
                          for e in eventos(sim, 'perda_prazo')],
                         [('empate', 5, None), ('antes', 5, 'bs01')])

    def test_multicpu_uma_cpu_por_pedido_com_esporadicas_sobrepostas(self):
        sim = simular(tarefa('bs1', 0, 1, 9, 9), tarefa('bs02', 0, 1, 9, 9),
                      tarefa('p', 0, 1, 4, 4), tarefa('esp', 0, 3, -1, 5, [0, 1]),
                      tarefa('extra', 1, 1, 0, 0), cpus=3)
        final = sim.executar_completa()
        execucoes_esp = [(e['tick'], e['ativacao'], e['id_servidor'], e['id_cpu'])
                         for e in eventos(sim, 'execucao') if e['id_tarefa'] == 'esp']
        self.assertEqual(execucoes_esp, [(0, 0, 'bs1', 1), (1, 0, 'bs1', 0),
            (1, 1, 'bs02', 1), (2, 0, 'bs1', 0), (2, 1, 'bs02', 1), (3, 1, 'bs02', 0)])
        self.assertIn((1, 'extra', 'bs1', 2), execucoes(sim))
        self.assertEqual([(e['ativacao'], e['tick']) for e in eventos(sim, 'conclusao')
                          if e['id_tarefa'] == 'esp'], [(0, 3), (1, 4)])
        self.assertEqual(final.conclusoes_b, {'esp': 2, 'extra': 1})
        self.assertEqual(final.tick, 37)

    def test_todos_os_offsets_apos_a_decima_requisicao(self):
        sim = simular(tarefa('bs1', 0, 1, 9, 9), tarefa('esp', 10, 1, -2, 1, range(0, 200, 2)))
        self.assertEqual(sim.executar_completa().tick, 209)
        self.assertEqual(sim.estado_atual.conclusoes_b, {'esp': 100})
        self.assertEqual([e['ativacao'] for e in eventos(sim, 'conclusao')], list(range(10, 210, 2)))
        self.assertEqual(eventos(sim, 'perda_prazo'), [])

    def test_espera_por_folga_ate_esgotar_carga_periodica(self):
        sim = simular(tarefa('p', 0, 2, 2, 2), tarefa('bs1', 0, 1, 1, 1),
                      tarefa('q', 0, 1, 0, 1))
        self.assertEqual(sim.executar_completa().tick, 21)
        self.assertEqual(execucoes(sim), [(20, 'q', 'bs1', 0)])
        self.assertEqual([(e['tick'], e['id_tarefa']) for e in eventos(sim, 'perda_prazo')], [(1, 'q')])

    def test_recalculo_depois_de_rewind_e_reducao_de_cpus(self):
        sim = simular(tarefa('bs1', 0, 1, 9, 9), tarefa('p', 0, 1, 9, 9),
                      tarefa('q', 0, 3, 0, 0), cpus=2)
        sim.avancar(2)
        sim.retroceder()
        anterior = sim.estado_atual
        with self.assertRaisesRegex(ValueError, 'não é suportado'):
            sim.remover_tarefa('bs1')
        self.assertIs(sim.estado_atual, anterior)
        self.assertEqual(len(sim.historico), 3)
        sim.configurar_sistema('EDF', 0, 1)
        self.assertEqual(len(sim.historico), 2)
        atendimento, = sim.estado_atual.atendimentos_b.values()
        self.assertEqual((atendimento.executado, atendimento.id_cpu), (1, None))
        self.assertEqual(next(iter(anterior.atendimentos_b.values())).id_cpu, 1)
        sim.avancar(2)
        self.assertEqual(execucoes(sim), [(0, 'q', 'bs1', 1), (1, 'q', 'bs1', 0), (2, 'q', 'bs1', 0)])
        self.assertEqual(sim.estado_atual.conclusoes_b, {'q': 1})
        sim.adicionar_tarefa('bs2', '#FF0000', 3, 1, 1, 1)
        self.assertEqual(sim.estado_atual.tarefas[-1].id, 'bs2')
        sim.modificar_tarefa_em_execucao('p', estado_tarefa=EstadoTarefa.SUSPENSA)
        with self.assertRaisesRegex(RuntimeError, 'tarefa p suspensa'):
            sim.executar_completa()

    def test_id_reservado_em_registro_nao_periodico(self):
        for id_ in ('bs01', 'ps01', 'ds02', 'ss03'):
            with self.subTest(id_=id_), self.assertRaisesRegex(ValueError, f'{id_}.*período positivo'):
                simular(tarefa(id_, 0, 1, 0, 0))
