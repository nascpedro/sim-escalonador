"""Gera o executável no mesmo diretório deste script.

Preparação (Python 3.11+ com Tkinter):
    python -m pip install customtkinter==6.0.0 drawsvg==2.4.2 pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.9
Uso:
    python gerar_executavel.py

Execute no sistema de destino e feche o simulador antes de reconstruí-lo.
Windows foi validado; Linux e macOS precisam de validação própria.
"""

import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def gerar_executavel():
    """Empacota os fontes e recursos; mantém os arquivos de trabalho temporários."""
    pasta = Path(__file__).resolve().parent
    for nome in ('gui.py', 'ociosa.xbm'):
        if not (pasta / nome).is_file():
            raise ValueError(f'Arquivo necessário ausente: {pasta / nome}')
    for modulo in ('PyInstaller', 'customtkinter', 'drawsvg'):
        if importlib.util.find_spec(modulo) is None:
            raise ValueError(f'{modulo} não instalado. Execute o comando de preparação no início deste script.')

    # O diretório temporário evita deixar build/ e .spec na pasta de entrega.
    with TemporaryDirectory(prefix='simulador-build-') as temporaria:
        comando = [
            sys.executable, '-B', '-m', 'PyInstaller',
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
    try:
        gerar_executavel()
    except (OSError, ValueError, subprocess.CalledProcessError) as erro:
        print(f'Erro ao gerar executável: {erro}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
