"""Prepara um ambiente isolado e gera o executável ao lado deste script.

Uso (Python 3.11+ com Tkinter):
    python gerar_executavel.py
    python gerar_executavel.py --preparar

Cria/reutiliza .venv-build e instala as dependências automaticamente, sem
ativação manual. --preparar instala somente o ambiente, sem gerar executável.
A primeira preparação precisa de internet. A pasta .venv-build é gerada
localmente: não deve ser enviada ao Moodle nem copiada para outro computador.
Execute no sistema de destino e feche o simulador antes de reconstruí-lo.
Windows foi validado; Linux e macOS precisam de validação própria.
"""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv

DEPENDENCIAS = (
    'customtkinter==6.0.0', 'drawsvg==2.4.2',
    'pyinstaller==6.22.3', 'pyinstaller-hooks-contrib==2026.9',
)


def preparar_ambiente(pasta):
    """Cria/reutiliza o ambiente e instala nele as versões usadas no projeto."""
    ambiente = pasta / '.venv-build'
    relativo = 'Scripts/python.exe' if sys.platform == 'win32' else 'bin/python'
    python = ambiente / relativo
    if not python.is_file():
        print(f'Criando ambiente: {ambiente}', flush=True)
        venv.EnvBuilder(with_pip=True).create(ambiente)

    # O caminho explícito instala os pacotes apenas no ambiente do projeto.
    print('Preparando dependências...', flush=True)
    subprocess.run([
        str(python), '-m', 'pip', '--disable-pip-version-check', 'install',
        *DEPENDENCIAS,
    ], cwd=pasta, check=True)
    return python


def gerar_executavel(pasta, python):
    """Empacota os fontes e recursos; mantém os arquivos de trabalho temporários."""
    # O diretório temporário evita deixar build/ e .spec na pasta de entrega.
    with TemporaryDirectory(prefix='simulador-build-') as temporaria:
        comando = [
            str(python), '-B', '-m', 'PyInstaller',
            '--noconfirm', '--clean', '--onefile', '--windowed',
            '--name', 'SimuladorSO', '--distpath', str(pasta),
            '--workpath', str(Path(temporaria) / 'build'),
            '--specpath', temporaria,
            '--collect-data', 'customtkinter',
            '--add-data', f'{pasta / "ociosa.xbm"}:.',
        ]
        # Inclui também informações e licenças das bibliotecas distribuídas.
        for pacote in ('customtkinter', 'drawsvg', 'darkdetect', 'packaging'):
            comando.extend(['--copy-metadata', pacote])
        comando.append('gui.py')
        subprocess.run(comando, cwd=pasta, check=True)

    nome = 'SimuladorSO.exe' if sys.platform == 'win32' else 'SimuladorSO'
    print(f'Executável gerado: {pasta / nome}')


def main():
    """Apresenta falhas de preparação ou empacotamento e retorna código de erro."""
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument('--preparar', action='store_true',
                            help='somente cria o ambiente e instala as dependências')
    args = argumentos.parse_args()
    try:
        if sys.version_info < (3, 11):
            raise ValueError('Use Python 3.11 ou mais recente.')
        pasta = Path(__file__).resolve().parent
        for nome in ('gui.py', 'ociosa.xbm'):
            if not (pasta / nome).is_file():
                raise ValueError(f'Arquivo necessário ausente: {pasta / nome}')
        python = preparar_ambiente(pasta)
        if args.preparar:
            print(f'Ambiente pronto: {python}')
        else:
            gerar_executavel(pasta, python)
    except (OSError, ValueError, subprocess.CalledProcessError) as erro:
        print(f'Erro ao gerar executável: {erro}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
