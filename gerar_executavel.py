"""Gera SimuladorSO.exe no Windows, em uma pasta externa aos fontes."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

DEPENDENCIAS = (
    'customtkinter==6.0.0', 'drawsvg==2.4.2',
    'pyinstaller==6.22.3', 'pyinstaller-hooks-contrib==2026.9',
)


def preparar_ambiente(pasta, ambiente, env):
    """Cria/reutiliza o ambiente e instala nele as versões usadas no projeto."""
    python = ambiente / 'Scripts/python.exe'
    if not python.is_file():
        print(f'Criando ambiente: {ambiente}', flush=True)
        subprocess.run([sys.executable, '-I', '-B', '-m', 'venv', str(ambiente)],
                       cwd=pasta, env=env, check=True)

    # Não aceitar como destino de instalação um interpretador sem venv.
    if not (ambiente / 'pyvenv.cfg').is_file():
        raise ValueError(f'Não é um ambiente virtual: {ambiente}')
    print('Preparando dependências...', flush=True)
    subprocess.run([
        str(python), '-I', '-B', '-m', 'pip', '--disable-pip-version-check', 'install', '--no-cache-dir',
        *DEPENDENCIAS,
    ], cwd=pasta, env=env, check=True)
    return python


def gerar_executavel(fontes, pasta, python, env):
    """Empacota os fontes e recursos; mantém os arquivos de trabalho temporários."""
    # O diretório temporário evita deixar build/ e .spec na pasta de entrega.
    with TemporaryDirectory(prefix='simulador-build-', dir=pasta) as temporaria:
        comando = [
            str(python), '-I', '-B', '-m', 'PyInstaller',
            '--noconfirm', '--clean', '--onefile', '--console',
            '--name', 'SimuladorSO', '--distpath', str(pasta),
            '--workpath', str(Path(temporaria) / 'build'),
            '--specpath', temporaria,
            '--collect-data', 'customtkinter',
            '--add-data', f'{fontes / "ociosa.xbm"}:.',
        ]
        # Inclui também informações e licenças das bibliotecas distribuídas.
        for pacote in ('customtkinter', 'drawsvg', 'darkdetect', 'packaging'):
            comando.extend(['--copy-metadata', pacote])
        comando.append(str(fontes / 'gui.py'))
        subprocess.run(comando, cwd=pasta, env=env, check=True)

    destino = pasta / 'SimuladorSO.exe'
    if not destino.is_file():
        raise ValueError(f'Executável esperado ausente: {destino}')
    print(f'Executável gerado: {destino}')


def main():
    """Apresenta falhas de preparação ou empacotamento e retorna código de erro."""
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument('--saida', type=Path, required=True, help='pasta de trabalho externa aos fontes')
    argumentos.add_argument('--preparar', action='store_true',
                            help='somente cria o ambiente e instala as dependências')
    args = argumentos.parse_args()
    try:
        if sys.platform != 'win32' or sys.version_info < (3, 11):
            raise ValueError('Use Python 3.11 ou mais recente com Tkinter no Windows.')
        fontes = Path(__file__).resolve().parent
        pasta = args.saida.resolve()
        if pasta.is_relative_to(fontes):
            raise ValueError('Use uma pasta de saída fora da árvore dos fontes.')
        for nome in ('gui.py', 'ociosa.xbm'):
            if not (fontes / nome).is_file():
                raise ValueError(f'Arquivo necessário ausente: {fontes / nome}')
        pasta.mkdir(parents=True, exist_ok=True)
        ambiente = pasta / 'venv'
        temporaria = pasta / 'tmp'
        temporaria.mkdir(exist_ok=True)
        env = dict(os.environ, TMP=str(temporaria), TEMP=str(temporaria),
                   PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', PYINSTALLER_CONFIG_DIR=str(pasta / 'cache'))
        python = preparar_ambiente(pasta, ambiente, env)
        if args.preparar:
            print(f'Ambiente pronto: {python}')
        else:
            gerar_executavel(fontes, pasta, python, env)
    except (OSError, ValueError, subprocess.CalledProcessError) as erro:
        print(f'Erro ao gerar executável: {erro}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
