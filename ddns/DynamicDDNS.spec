# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources/app.ico', 'resources'),
        ('resources/app.png', 'resources'),
        ('ui_vue/dist', 'ui_vue/dist'),
    ],
    hiddenimports=[
        'PIL._tkinter_finder',
        'src.core', 'src.api', 'src.providers', 'src.utils',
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
    ],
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
    name='DynamicDDNS',
    debug=False,
    bootloader_ignore_signals=False,
    # Windows has no `strip`/`upx` by default; enabling them causes
    # FileNotFoundError: [WinError 2] 系统找不到指定的文件
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/app.ico',
)
