# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources/app.ico', 'resources'),
        ('resources/app.png', 'resources'),
        ('web', 'web'),
    ] + collect_data_files('imageio_ffmpeg'),
    hiddenimports=[
        'webview',
        'webview.platforms.winforms',
        'webview.platforms.win32',
        'webview.platforms.edgechromium',
        'webview.platforms.qt',
        'webview.dom',
        'clr',
        'clr_loader',
        'pythonnet',
        'proxy_tools',
        'typing_extensions',
        'yt_dlp',
        'imageio_ffmpeg',
    ] + collect_submodules('yt_dlp'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'turtle',
        'unittest',
        'test',
        'pdb',
        'ensurepip',
        'curses',
        'idlelib',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='DevToolbox',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    # 从 D 盘启动时写不进 %TEMP%。解压到启动目录下的 vh-unpack（双击时即 exe 所在目录）。
    runtime_tmpdir='vh-unpack',
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/app.ico',
)
