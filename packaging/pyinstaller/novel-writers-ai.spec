import os
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).resolve().parents[1]
build = root / "build" / "pyinstaller"
name = "novel-writers-ai"
windows = sys.platform == "win32"

datas = [
    (str(root / "config.yaml"), "."),
    (str(root / "alembic.ini"), "."),
    # Alembic reads the migration scripts from disk in revision order.
    (str(root / "migrations" / "env.py"), "migrations"),
    (str(root / "migrations" / "versions" / "*.py"), "migrations/versions"),
    (str(root / "apps" / "frontend" / "out"), "apps/frontend/out"),
    (str(build / "release-version.txt"), "."),
    (str(build / "fonts"), "fonts"),
]
datas += collect_data_files("docx", includes=["templates/**"])
datas += copy_metadata("chromadb")

analysis = Analysis(
    [str(root / "apps" / "standalone.py")],
    pathex=[str(root)],
    datas=datas,
    hiddenimports=[
        # These implementations are loaded by name from configuration strings.
        "chromadb.api.rust",
        "chromadb.telemetry.product.posthog",
        "chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2",
        "onnxruntime",
        "tokenizers",
        "uharfbuzz",
        "sqlalchemy.dialects.postgresql.psycopg2",
        "sqlalchemy.dialects.sqlite.pysqlite",
        "uvicorn.loops.asyncio",
        "uvicorn.lifespan.on",
        "uvicorn.protocols.http.h11_impl",
    ],
    # fpdf imports unittest.mock while loading PDF signing support.
    excludes=["pytest", "tkinter", "IPython", "matplotlib", "notebook", "torch", "transformers"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [], exclude_binaries=True, name=name,
    console=not (windows and os.environ.get("NOVEL_WINDOWED_BUILD") == "1"),
    icon=str(root / "apps/frontend/src/app/favicon.ico") if windows else None,
    version=str(build / "windows-version.txt") if windows else None,
    upx=False,
)
coll = COLLECT(exe, analysis.binaries, analysis.datas, name=name, upx=False)
