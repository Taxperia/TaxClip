# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
hiddenimports += collect_submodules('PySide6.QtSvg')
hiddenimports += collect_submodules('PySide6.QtMultimedia')


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets'), ('styles', 'styles'), ('version.txt', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Uygulamanın kullanmadığı ağır paketler: derleme ortamında kuruluysa
    # PyInstaller bunları da toplayıp paketi ~1 GB'a çıkarıyordu.
    excludes=[
        'torch', 'torchvision', 'torchaudio', 'scipy', 'onnxruntime', 'av',
        'imageio', 'imageio_ffmpeg', 'sklearn', 'pandas', 'matplotlib',
        'tensorflow', 'transformers', 'sympy', 'numba', 'llvmlite',
        'IPython', 'jupyter', 'notebook', 'tkinter', 'pytest',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TaxClip',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='version_info.txt',
    icon=['assets\\icons\\logo.ico'],
    contents_directory='runtime',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='TaxClip',
)
