# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['../../../src/user_interface.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('../../../res/docu_assistant.png', 'res'),
        ('../../../licenses', 'licenses'),
        ('../../../src/translations', 'translations'),
    ],
    hiddenimports=[],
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
    name='docu_assistant',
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
    icon='../../../res/docu_assistant.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='docu_assistant',
)
