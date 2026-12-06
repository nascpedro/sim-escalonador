"""CLI e API de exportação SVG por drawsvg, sem abrir a interface."""
import sys

from admissao import ErroAdmissao
from engine import Simulacao
from gantt import exportar_svg
from parser import carregar_configuracao, carregar_configuracao_b


def mensagem_recusa(erro, sugestao):
    return f'{erro}\n\nSugestão: {sugestao}'


def abrir_simulacao(caminho, *, projeto_b=True):
    """Monta uma candidata; só retorna depois que a leitura e a admissão passarem."""
    linhas = {}
    try:
        if projeto_b:
            estado, algoritmo, avisos = carregar_configuracao_b(caminho, linhas=linhas)
        else:
            estado, algoritmo, avisos = carregar_configuracao(caminho)
        return Simulacao(estado, algoritmo, projeto_b=projeto_b), avisos
    except ErroAdmissao as erro:
        linha = linhas[erro.id_tarefa]
        if erro.id_tarefa is None:
            motivo = f'Linha {linha} (cabeçalho; análise do conjunto): {erro}'
            sugestao = 'Revise as durações, períodos e capacidades, ou informe mais CPUs no cabeçalho.'
        else:
            motivo = f'Linha {linha}: {erro}'
            sugestao = ('Inclua um servidor BS, PS, DS ou SS.' if 'sem servidor' in str(erro) else
                        'Revise a duração, o prazo, o período e a capacidade do registro indicado.')
        raise ValueError(mensagem_recusa(motivo, sugestao)) from erro
    except OSError as erro:
        raise ValueError(mensagem_recusa(f'Linha indisponível: {erro}',
            'Confira o caminho e a permissão de leitura e tente abrir novamente.')) from erro
    except ValueError as erro:
        raise ValueError(mensagem_recusa(erro,
            'Revise a linha indicada, salve em UTF-8 e abra novamente. Consulte o formato no README.')) from erro


def _emitir(texto, stream):
    # Uma execução via pythonw pode não ter streams; o build B usa console.
    if stream is not None:
        print(texto, file=stream)


def main(argv=None):
    """CLI: python exporter.py arquivo.txt saida.svg; erros esperados sem traceback."""
    import argparse
    if getattr(sys, 'frozen', False):
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding='utf-8')
    argumentos = argparse.ArgumentParser(description='Exporta o Gantt SVG completo do Projeto B.')
    argumentos.add_argument('--projeto-a', action='store_true', help='usa as regras históricas do Projeto A')
    argumentos.add_argument('configuracao', help='Arquivo de configuração UTF-8')
    argumentos.add_argument('saida', help='Caminho do arquivo SVG de destino')
    args = argumentos.parse_args(argv)
    try:
        simulacao, avisos = abrir_simulacao(args.configuracao, projeto_b=not args.projeto_a)
        for aviso in avisos:
            _emitir(f'Aviso: {aviso}', sys.stderr)
        simulacao.executar_completa()
        destino = exportar_svg(simulacao, args.saida)
    except (OSError, ValueError, RuntimeError) as erro:
        _emitir(f'Erro: {erro}', sys.stderr)
        return 1
    _emitir(f'SVG exportado: {destino}', sys.stdout)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
