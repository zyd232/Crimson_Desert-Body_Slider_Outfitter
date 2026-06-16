# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Body Slider Outfitter
"""
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None

# Directories to exclude (project working/data directories)
exclude_dirs = [
    ".backup",
    ".github",
    ".git",
    ".vscode",
    "build",
    "char_config",
    "error_report",
    "exported_outfit",
    "exported_pack",
    "graphify-out",
    "language",
    "original_body",
    "original_outfit",
    "README",
    "target_body",
    "temp",
    "__pycache__",
]

# Specific root-level files to exclude
exclude_root_files = [
    ".graphifyignore",
    "BodySliderOutfitter.spec",
    "build.bat",
    "config.json",
    "convert_icon.py",
    "requirements.txt"
]

# Collect core resources (data files in core/)
core_datas = collect_data_files("core")

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=None,
    datas=core_datas,
    hiddenimports=[
        # Core
        'trimesh',
        'numpy',
        'scipy',
        'scipy.spatial',

        # GUI
        'PyQt6',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtOpenGL',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'jupyter_client',
        'ipykernel',
        'notebook',
        'IPython',
        'pyvista',
        'pyvistaqt',
        'vtk',
        'vtkmodules',
        # CuPy excluded to reduce package size (GPU acceleration optional)
        'cupy',
        'cupy_backends',
        'cupyx',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Remove excluded dirs and specific root files from datas
filtered_datas = []
for item in a.datas:
    if isinstance(item, (list, tuple)):
        if len(item) < 2:
            filtered_datas.append(item)
            continue
        src, dst = item[0], item[1]
        dst_str = str(dst).lower().replace("\\", "/")

        # exclude project directories
        if any(dst_str.startswith(d + "/") for d in exclude_dirs):
            continue

        # exclude specific root files (no '/' in dst)
        if "/" not in dst_str and dst_str in [f.lower() for f in exclude_root_files]:
            continue

        filtered_datas.append(item)
    else:
        filtered_datas.append(item)
a.datas = filtered_datas

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Body Slider Outfitter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='core/assets/icon.ico',
)