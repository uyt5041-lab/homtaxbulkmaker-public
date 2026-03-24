# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.hooks import copy_metadata
import sys

datas = [('app', 'app'), ('streamlit_app.py', '.'), ('resources', 'resources'), ('data/converted/.gitkeep', 'data/converted'), ('data/generated/.gitkeep', 'data/generated'), ('data/raw_upload/.gitkeep', 'data/raw_upload')]
binaries = []
hiddenimports = []
datas += copy_metadata('streamlit')
datas += copy_metadata('altair')
datas += copy_metadata('pandas')
datas += copy_metadata('openpyxl')
datas += copy_metadata('xlrd')
datas += copy_metadata('xlwt')
hiddenimports += ['xlrd', 'xlwt']
if sys.platform == "win32":
    hiddenimports += ['pythoncom', 'pywintypes', 'win32com', 'win32com.client']
tmp_ret = collect_all('streamlit')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['run_desktop.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='HometaxBulkMaker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='HometaxBulkMaker',
)
app = BUNDLE(
    coll,
    name='HometaxBulkMaker.app',
    icon=None,
    bundle_identifier=None,
)
