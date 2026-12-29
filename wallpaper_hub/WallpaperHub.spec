# -*- mode: python ; coding: utf-8 -*-

import re
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vi

version = (Path(SPECPATH) / 'release' / 'VERSION').read_text(encoding='ascii').strip()
if not re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}', version):
    raise ValueError('release/VERSION must be MAJOR.MINOR.PATCH')
parts = tuple(map(int, version.split('.'))) + (0,)
if max(parts) > 65535:
    raise ValueError('Windows version components must be <= 65535')

win_version = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=parts, prodvers=parts),
    kids=[
        vi.StringFileInfo([vi.StringTable('080404B0', [
            vi.StringStruct('FileDescription', 'Wallpaper Hub 试用版'),
            vi.StringStruct('FileVersion', version),
            vi.StringStruct('InternalName', 'WallpaperHub'),
            vi.StringStruct('OriginalFilename', 'WallpaperHub.exe'),
            vi.StringStruct('ProductName', 'Wallpaper Hub'),
            vi.StringStruct('ProductVersion', version),
        ])]),
        vi.VarFileInfo([vi.VarStruct('Translation', [0x0804, 1200])]),
    ],
)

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
        'src.core',
        'src.core.aggregator',
        'src.core.categories',
        'src.core.config',
        'src.core.search_cache',
        'src.core.downloader',
        'src.core.policy',
        'src.providers.met',
        'src.providers.openverse',
        'src.providers.artic',
        'src.providers.cleveland',
        'src.providers',
        'src.providers.base',
        'src.api',
        'src.utils',
        'webview',
        'webview.platforms.winforms',
        'webview.platforms.win32',
        'webview.platforms.edgechromium',
        'clr',
        'clr_loader',
        'pythonnet',
        'proxy_tools',
        'typing_extensions',
        'httpx',
        'httpcore',
        'h11',
        'certifi',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'turtle', 'unittest', 'test', 'pdb'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 单文件。从 D 盘启动时写不进 %TEMP%，所以解压到启动目录下的 vh-unpack
# 安装版快捷方式也需要将工作目录设为当前用户可写的应用目录。
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='WallpaperHub',
    version=win_version,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir='vh-unpack',
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/app.ico',
)
