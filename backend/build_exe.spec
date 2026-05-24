# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置
运行: pyinstaller build_exe.spec
"""

import sys
from pathlib import Path

# 路径配置
backend_dir = Path(SPECPATH)  # SPECPATH 是 PyInstaller 内置变量，指向 spec 所在目录
frontend_dir = backend_dir.parent / "frontend"
output_name = "A股回测系统"

a = Analysis(
    ['server.py'],
    pathex=[str(backend_dir)],
    binaries=[],
    datas=[
        # 打包前端文件
        (str(frontend_dir / "index.html"), "frontend"),
        (str(frontend_dir / "app.js"), "frontend"),
    ],
    hiddenimports=[
        'fastapi',
        'uvicorn',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'tushare',
        'pandas',
        'numpy',
        'numpy._core',
        'numpy._core.multiarray',
        'pydantic',
        'requests',
        'starlette',
        'starlette.routing',
        'starlette.staticfiles',
        'starlette.responses',
        'starlette.middleware',
        'starlette.middleware.cors',
        'anyio',
        'anyio._backends',
        'anyio._backends._asyncio',
        'h11',
        'httptools',
        'websockets',
        'watchfiles',
        'python-dotenv',
        'typing_extensions',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'scipy',
        'PIL',
        'cv2',
        'pytest',
        'setuptools',
        'pip',
        'wheel',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name=output_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # 显示控制台窗口，方便看日志和 Ctrl+C 停止
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # 如需图标可替换为 'icon.ico' 路径
)
