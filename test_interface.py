"""Abertura, intervenções da interface e exportação dos Projetos A/B."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic
import tkinter as tk
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from exporter import main
from gantt import EVENTOS, geometria_gantt, tamanho_gantt
from gui import DialogoTarefa, JanelaSimulador

PASTA = Path(__file__).resolve().parent
SVG = '{http://www.w3.org/2000/svg}'
COR_CONCLUSAO = EVENTOS['conclusao'][1]
CONCLUSOES_SIMULTANEAS = 'EDF;0;2\nBS1;112233;2;1;6;6\nE;ABCDEF;0;3;-1;5;0,1\n'


class TestAberturaB(unittest.TestCase):
    def setUp(self):
        temporaria = TemporaryDirectory(dir=os.environ.get('SIMULADOR_TEST_TMP'))
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)
        self.svg = self.pasta / 'saída.svg'

    def exportar(self, entrada, *opcoes):
        saida = StringIO()
        with redirect_stderr(saida), redirect_stdout(saida):
            codigo = main([str(entrada), str(self.svg), *opcoes])
        return codigo, saida.getvalue()

    def test_cli_misto_ate_svg(self):
        self.assertEqual(self.exportar(PASTA / 'misto-b.txt')[0], 0)
        raiz = ElementTree.parse(self.svg).getroot()
        textos = {t.text for t in raiz.iter(SVG + 'text')}
        self.assertTrue({'CPU 0', 'CPU 1', 'Servidor ss1', 'Esporádica esp',
                         'Aperiódica sem-prazo', 'Servidor em serviço (faixa)'}.issubset(textos))
        faixas = [e for e in raiz.iter(SVG + 'rect') if e.get('fill') == '#294D29'
                  and e.get('height') == '5']
        self.assertEqual({r.get('y') for r in faixas}, {'50', '80'})
        self.assertEqual(sum(float(r.attrib['width']) for r in faixas), 5 * 24)

    def test_cli_svg_preserva_rotulo_com_acentos_e_sintaxe_xml(self):
        entrada = self.pasta / 'acentos e símbolos.txt'
        entrada.write_text('EDF;0;1\nSS1;113355;0;1;3;3\nP&D<Á;00FF00;0;1;0;0\n', encoding='utf-8')
        self.assertEqual(self.exportar(entrada)[0], 0)
        textos = {t.text for t in ElementTree.parse(self.svg).iter(SVG + 'text')}
        self.assertIn('Aperiódica p&d<á', textos)

    def test_svg_marca_conclusoes_simultaneas_nas_duas_cpus(self):
        entrada = self.pasta / 'simultaneas.txt'
        entrada.write_text(CONCLUSOES_SIMULTANEAS, encoding='utf-8')
        self.assertEqual(self.exportar(entrada)[0], 0)
        raiz = ElementTree.parse(self.svg)
        barras = [e for e in raiz.iter(SVG + 'rect') if e.get('fill') == '#ABCDEF'
                  and e.get('height') == '20' and float(e.attrib['y']) >= 110]
        self.assertEqual(len(barras), 2)
        marcadores = [tuple(map(float, re.findall(r'-?\d+(?:\.\d+)?', e.attrib['d'])))
                      for e in raiz.iter(SVG + 'path') if e.get('fill') == COR_CONCLUSAO]
        self.assertEqual(len(marcadores), 3)  # Duas conclusões e a legenda.
        for barra in barras:
            fim = float(barra.attrib['x']) + float(barra.attrib['width'])
            base = float(barra.attrib['y']) + float(barra.attrib['height'])
            self.assertEqual(sum(x == fim and base <= y < base + 10
                                 for *_, x, y in marcadores), 1)

    def test_exemplo_edf_preservado_em_b_e_a(self):
        for opcoes, esperado in (((), True), (('--projeto-a',), False)):
            with self.subTest(opcoes=opcoes):
                self.assertEqual(self.exportar(PASTA / 'exemplo_edf.txt', *opcoes)[0], 0)
                textos = [t.text for t in ElementTree.parse(self.svg).iter(SVG + 'text')]
                self.assertIn('Gantt · EDF · 0 a 94 ticks', textos)
                self.assertEqual('Aperiódica 5' in textos, esperado)

    def test_recusa_identifica_linha_e_nunca_sobrescreve_svg(self):
        entrada = self.pasta / 'inválida.txt'
        self.svg.write_text('anterior', encoding='utf-8')
        for dados, linha, motivo in (
                ('\nEDF;0;1\n\nesp;123456;0;1;-5;1;0,4\n', 4, 'intervalo mínimo'),
                ('\nEDF;0;1\n\nesp;123456;0;1;-5;1;0,5\n', 4, 'sem servidor'),
                ('\nEDF;0;1\np;123456;0;3;5;5\nq;654321;0;3;5;5\n', 2, 'utilização'),
                ('EDF;0;1\n\np;123456;0;2;5;1\n', 3, 'excede o prazo')):
            with self.subTest(motivo=motivo):
                entrada.write_text(dados, encoding='utf-8')
                codigo, texto = self.exportar(entrada)
                self.assertEqual(codigo, 1)
                for esperado in (f'Linha {linha}', motivo, 'Sugestão:'):
                    self.assertIn(esperado, texto)
                self.assertEqual(self.svg.read_text(encoding='utf-8'), 'anterior')

    def test_cli_recusa_arquivo_ilegivel_e_utf8_invalido(self):
        entrada = self.pasta / 'inválida.txt'
        codigo, texto = self.exportar(entrada)
        self.assertEqual(codigo, 1)
        self.assertIn('Linha indisponível', texto)
        self.assertIn('permissão de leitura', texto)
        entrada.write_bytes(b'EDF;0;1' + bytes([13, 10, 13, 10, 255]))
        codigo, texto = self.exportar(entrada)
        self.assertEqual(codigo, 1)
        self.assertIn('Linha 3', texto)
        self.assertIn('UTF-8', texto)
        self.assertFalse(self.svg.exists())

    def test_cli_recusa_cor_invalida_sem_sobrescrever_svg(self):
        entrada = self.pasta / 'cor.txt'
        entrada.write_text('EDF;0;1\np;##123456;0;1;0;0\n', encoding='utf-8')
        self.svg.write_bytes(b'anterior')
        codigo, texto = self.exportar(entrada)
        self.assertEqual(codigo, 1)
        for esperado in ('Linha 2', 'cor deve ser RGB hexadecimal', 'Sugestão:'):
            self.assertIn(esperado, texto)
        self.assertEqual(self.svg.read_bytes(), b'anterior')

    def test_cli_recusa_caractere_invalido_no_id_sem_sobrescrever_svg(self):
        entrada = self.pasta / 'controle.txt'
        self.svg.write_bytes(b'anterior')
        for id_, codigo_unicode in (('req\vX', 'U+000B'), ('\vreq', 'U+000B'),
                                    ('req\v', 'U+000B'), ('\v', 'U+000B'),
                                    ('req\ufffeX', 'U+FFFE')):
            with self.subTest(id_=id_):
                entrada.write_text(f'EDF;0;1\nSS1;112233;0;1;3;3\n{id_};ABCDEF;0;1;0;0\n',
                                   encoding='utf-8')
                codigo, texto = self.exportar(entrada)
                self.assertEqual(codigo, 1)
                for esperado in ('Linha 3', 'ID', codigo_unicode, 'Sugestão:'):
                    self.assertIn(esperado, texto)
                self.assertEqual(self.svg.read_bytes(), b'anterior')


class TestJanelaB(unittest.TestCase):
    def setUp(self):
        try:
            self.janela = JanelaSimulador()
        except tk.TclError as erro:
            if 'no display name' in str(erro) or 'couldn\'t connect to display' in str(erro):
                self.skipTest(str(erro))
            raise
        self.addCleanup(self.janela.fechar)
        self.janela.update()

    def test_arquivo_gantt_e_recusa_preservam_snapshot_e_canvas(self):
        self.assertTrue(self.janela.carregar_arquivo(PASTA / 'misto-b.txt'))
        sim = self.janela.simulacao
        assert sim is not None
        sim.avancar(2)
        self.janela.atualizar()
        tela = self.janela.canvas
        faixas = [item for item in tela.find_all() if tela.type(item) == 'rectangle'
                  and tela.itemcget(item, 'fill') == '#294D29'
                  and tela.coords(item)[3] - tela.coords(item)[1] == 5]
        self.assertEqual({tela.coords(item)[1] for item in faixas}, {50, 80})
        self.janela.retroceder()
        snapshot = sim.estado_atual
        historico = list(sim.historico)
        itens = tela.find_all()
        with patch('gui.messagebox.showwarning') as aviso:
            self.assertFalse(self.janela.carregar_arquivo(PASTA / 'sobreposicao.txt'))
        mensagem = aviso.call_args.args[1]
        for esperado in ('Linha 2', 'excede o período', 'Sugestão:'):
            self.assertIn(esperado, mensagem)
        self.assertIs(self.janela.simulacao, sim)
        self.assertEqual(self.janela.caminho, PASTA / 'misto-b.txt')
        self.assertIs(sim.estado_atual, snapshot)
        self.assertEqual(sim.historico, historico)
        self.assertEqual(tela.find_all(), itens)

    def test_gui_executa_misto_e_exporta_ao_lado_sem_sobrescrever(self):
        with TemporaryDirectory(dir=os.environ.get('SIMULADOR_TEST_TMP')) as pasta:
            entrada = Path(pasta) / 'cópia mista.txt'
            entrada.write_bytes((PASTA / 'misto-b.txt').read_bytes())
            anterior = entrada.with_name('cópia mista-gantt.svg')
            anterior.write_text('anterior', encoding='utf-8')
            self.assertTrue(self.janela.carregar_arquivo(entrada))
            self.janela.executar_completa()
            limite = monotonic() + 5
            while self.janela.timer is not None and monotonic() < limite:
                self.janela.after(5, self.janela.quit)
                self.janela.mainloop()
            self.assertIsNone(self.janela.timer, 'A GUI não terminou o cenário no tempo do teste.')
            self.assertEqual(anterior.read_text(encoding='utf-8'), 'anterior')
            raiz = ElementTree.parse(entrada.with_name('cópia mista-gantt-2.svg'))
            textos = {e.text for e in raiz.iter(SVG + 'text')}
            self.assertIn('Servidor ss1', textos)
            sim = self.janela.simulacao
            assert sim is not None
            self.assertEqual(sim.estado_atual.conclusoes_b, {'esp': 2, 'sem-prazo': 1})

    def test_canvas_marca_conclusoes_simultaneas_nas_duas_cpus(self):
        with TemporaryDirectory(dir=os.environ.get('SIMULADOR_TEST_TMP')) as pasta:
            entrada = Path(pasta) / 'simultaneas.txt'
            entrada.write_text(CONCLUSOES_SIMULTANEAS, encoding='utf-8')
            self.assertTrue(self.janela.carregar_arquivo(entrada))
            sim = self.janela.simulacao
            assert sim is not None
            sim.executar_completa()
            self.janela.atualizar()
        dados = self.janela.dados_gantt
        assert dados is not None
        conclusoes = [e for e in dados[3] if e['tipo'] == 'conclusao']
        self.assertEqual({(e['tick'], e['id_cpu'], e['ativacao']) for e in conclusoes},
                         {(5, 0, 0), (5, 1, 1)})
        _, _, sublinhas, _ = geometria_gantt(dados)
        _, _, margem = tamanho_gantt(dados, self.janela.escala)
        x = margem + 5 * self.janela.escala
        tela = self.janela.canvas
        marcadores = [tela.coords(i) for i in tela.find_all() if tela.type(i) == 'polygon'
                      and tela.itemcget(i, 'fill') == COR_CONCLUSAO]
        self.assertEqual(len(marcadores), 3)
        for cpu in (0, 1):
            y = sublinhas['e', cpu]
            self.assertEqual(sum(mx == x and y + 20 <= my < y + 30
                                 for *_, mx, my in marcadores), 1)

    @staticmethod
    def preencher(entrada, valor):
        entrada.delete(0, 'end')
        entrada.insert(0, valor)

    def test_formulario_recusa_controle_no_id_sem_alterar_entrada_ou_historico(self):
        self.assertTrue(self.janela.carregar_arquivo(PASTA / 'misto-b.txt'))
        sim = self.janela.simulacao
        assert sim is not None
        sim.avancar(2)
        self.janela.retroceder()
        atual = sim.estado_atual
        historico = tuple(sim.historico)
        dialogo = DialogoTarefa(self.janela)
        self.addCleanup(lambda: dialogo.destroy() if dialogo.winfo_exists() else None)
        assert dialogo.tipo is not None
        dialogo.tipo.set('Aperiódica')
        dialogo.sugerir()
        for id_ in ('req\vX', '\vreq'):
            with self.subTest(id_=id_):
                self.preencher(dialogo.identificador, id_)
                with patch('gui.messagebox.showwarning') as aviso:
                    self.assertFalse(dialogo.salvar())
                aviso.assert_called_once()
                for esperado in ('ID', 'U+000B', 'Sugestão:'):
                    self.assertIn(esperado, aviso.call_args.args[1])
                self.assertEqual(dialogo.identificador.get(), id_)
                self.assertIs(sim.estado_atual, atual)
                self.assertEqual(len(sim.historico), len(historico))
                for depois, antes in zip(sim.historico, historico):
                    self.assertIs(depois, antes)

    def test_formulario_recusa_cor_sem_autocorrigir_nem_descartar_futuro(self):
        self.assertTrue(self.janela.carregar_arquivo(PASTA / 'misto-b.txt'))
        sim = self.janela.simulacao
        assert sim is not None
        sim.avancar(2)
        self.janela.retroceder()
        tick = sim.instante_atual
        atual = sim.estado_atual
        futuro = sim.historico[tick + 1]
        tamanho = len(sim.historico)
        dialogo = DialogoTarefa(self.janela)
        assert dialogo.tipo is not None
        dialogo.tipo.set('Aperiódica')
        dialogo.sugerir()
        cor = dialogo.campos['cor']
        self.preencher(cor, '##123456')
        with patch('gui.messagebox.showwarning') as aviso:
            self.assertFalse(dialogo.salvar())
        aviso.assert_called_once()
        for esperado in ('cor deve ser RGB hexadecimal', 'Sugestão:', 'RRGGBB'):
            self.assertIn(esperado, aviso.call_args.args[1])
        self.assertEqual(cor.get(), '##123456')
        self.assertEqual(sim.instante_atual, tick)
        self.assertEqual(len(sim.historico), tamanho)
        self.assertIs(sim.estado_atual, atual)
        self.assertIs(sim.historico[tick + 1], futuro)
        self.janela.avancar()
        self.assertIs(sim.estado_atual, futuro)

    def test_formulario_inclui_tipos_e_mantem_entrada_recusada(self):
        self.janela.nova()
        sim = self.janela.simulacao
        assert sim is not None
        self.assertTrue(sim.projeto_b)
        for tipo in ('BS', 'PS', 'DS', 'SS', 'Periódica', 'Aperiódica', 'Esporádica'):
            with self.subTest(tipo=tipo):
                dialogo = DialogoTarefa(self.janela)
                try:
                    assert dialogo.tipo is not None and dialogo.offsets is not None
                    dialogo.tipo.set(tipo)
                    dialogo.sugerir()
                    if tipo == 'Esporádica':
                        sim.avancar()
                        sim.retroceder()
                        futuro = sim.historico[1]
                        self.preencher(dialogo.offsets, '0,mal')
                        with patch('gui.messagebox.showwarning') as aviso:
                            self.assertFalse(dialogo.salvar())
                        self.assertIn('Sugestão:', aviso.call_args.args[1])
                        self.assertEqual(dialogo.offsets.get(), '0,mal')
                        self.assertIs(sim.historico[1], futuro)
                        self.preencher(dialogo.offsets, '0,50')
                    self.assertTrue(dialogo.salvar())
                finally:
                    if dialogo.winfo_exists():
                        dialogo.destroy()
        tarefas = sim.estado_atual.tarefas
        self.assertEqual([t.id for t in tarefas[:4]], ['bs1', 'ps1', 'ds1', 'ss1'])
        self.assertEqual(tarefas[-2].periodo, 0)
        self.assertEqual(tarefas[-2].prazo, 0)
        self.assertEqual(tarefas[-1].instantes_relativos, [0, 50])
        self.assertEqual(len(sim.historico), 1)
        self.janela.seletor.set('Tarefa ss1')
        self.janela.selecionar_tarefa()
        self.assertEqual(self.janela.botao_editar.cget('state'), 'disabled')
        self.assertEqual(self.janela.botao_remover.cget('state'), 'disabled')
        detalhes = self.janela.detalhes.get('1.0', 'end')
        self.assertIn('Servidor SS', detalhes)
        self.assertIn('Editar e Remover só estão disponíveis para tarefas periódicas', detalhes)
        self.janela.seletor.set(f'Tarefa {tarefas[4].id}')
        self.janela.selecionar_tarefa()
        self.assertEqual(self.janela.botao_editar.cget('state'), 'normal')
        self.assertEqual(self.janela.botao_remover.cget('state'), 'normal')
        self.assertNotIn('Editar e Remover', self.janela.detalhes.get('1.0', 'end'))
