"""Local-only API and static workbench. Uploads are transient and never published."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import zipfile

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .errors import ImportProblem
from .dispatch import import_recording
from .registry import capabilities

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_UPLOAD_BYTES = 512*1024*1024
MAX_FILES = 2048


def safe_relative(name):
    value = str(name or '').replace('\\', '/')
    path = PurePosixPath(value)
    if not value or path.is_absolute() or re.match(r'^[a-zA-Z]:', value) or any(p in ('..', '') for p in path.parts) or '\x00' in value:
        raise ImportProblem('Upload filenames must be safe relative paths inside one recording bundle.', 'unsafe_path', status=400)
    if path.parts[0].startswith('.') or any(p == '.git' for p in path.parts):
        raise ImportProblem('Hidden/control paths are not recording files.', 'unsafe_path', status=400)
    return path


def expand_archives(root):
    """Bounded ZIP bundles for BIDS / vendor directories; never execute content."""
    archives = [p for p in root.rglob('*') if p.is_file() and p.suffix.lower()=='.zip']
    if len(archives)>1: raise ImportProblem('Use one complete ZIP bundle or explicit companion files per import.')
    for archive in archives:
        try:
            with zipfile.ZipFile(archive) as z:
                infos = z.infolist()
                if len(infos)>MAX_FILES: raise ImportProblem('ZIP contains too many entries.', 'preview_limit')
                total = sum(info.file_size for info in infos)
                if total>MAX_UPLOAD_BYTES: raise ImportProblem('Expanded ZIP exceeds 512 MB.', 'preview_limit')
                for info in infos:
                    if info.flag_bits & 1: raise ImportProblem('Encrypted ZIP is not supported.', 'unsupported_variant')
                    if (info.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ImportProblem('Archive symlinks are not followed.', 'unsafe_path')
                    if info.file_size>max(1,info.compress_size)*1000:
                        raise ImportProblem('Archive expansion ratio exceeds the local limit.', 'preview_limit')
                    rel = safe_relative(info.filename.rstrip('/'))
                    dest = root/Path(rel)
                    if not dest.resolve().is_relative_to(root.resolve()): raise ImportProblem('Unsafe archive path.', 'unsafe_path')
                    if info.is_dir(): dest.mkdir(parents=True,exist_ok=True); continue
                    if dest.exists(): raise ImportProblem('Archive collides with another supplied file.', 'duplicate_filename')
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(info) as src, dest.open('wb') as out:
                        copied=0
                        while chunk:=src.read(1024*1024):
                            copied+=len(chunk)
                            if copied>info.file_size or copied>MAX_UPLOAD_BYTES:
                                raise ImportProblem('Archive member exceeds declared bounds.', 'preview_limit')
                            out.write(chunk)
        except ImportProblem: raise
        except (zipfile.BadZipFile, RuntimeError) as exc: raise ImportProblem(f'Invalid ZIP bundle: {exc}') from exc
        archive.unlink()


def create_app(*, project_root=None, allow_origins=None):
    root = Path(project_root or PROJECT_ROOT).resolve()
    origins = list(allow_origins or [])
    if any(origin == '*' or not re.match(r'^https?://[^/]+(?::\d+)?$', origin) for origin in origins):
        raise ValueError('Allow exact HTTP(S) origins only, without paths or wildcard.')
    app = FastAPI(title='NeuroScope local scientific reader', version=__version__,
                  description='Transient local file interpretation with explicit metadata and bounded previews. No diagnosis or scientific validation implied.')
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','[::1]','testserver'])
    if origins:
        app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST'],allow_headers=['Content-Type'],allow_credentials=False)

    @app.exception_handler(ImportProblem)
    async def expected_error(request, exc):
        return JSONResponse(exc.payload(),status_code=exc.status)

    @app.get('/api/health')
    def health():
        return {'status':'ok','version':__version__,'storage':'transient per-request','host':'loopback only by CLI default'}

    @app.get('/api/capabilities')
    def get_capabilities():
        return capabilities()

    @app.post('/api/import')
    async def import_upload(request: Request, files: list[UploadFile] = File(...), metadata: str = Form('{}')):
        origin = request.headers.get('origin')
        # CORS alone doesn't stop simple form POSTs. Also refuse foreign browser origins.
        if origin and origin not in origins and not re.match(r'^http://(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$',origin):
            raise ImportProblem('This local service permits its own origin only unless --allow-origin explicitly permits the website.', 'origin_not_allowed', status=403)
        if not files or len(files)>MAX_FILES:
            raise ImportProblem(f'Supply between 1 and {MAX_FILES} files.', 'preview_limit')
        try:
            meta = json.loads(metadata,parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
        except (json.JSONDecodeError,ValueError) as exc:
            raise ImportProblem('metadata must be a finite JSON object.', 'invalid_metadata') from exc
        if not isinstance(meta,dict): raise ImportProblem('metadata must be a JSON object.', 'invalid_metadata')
        total=0
        try:
            with tempfile.TemporaryDirectory(prefix='neuroscope-upload-') as directory:
                staged = Path(directory)
                for upload in files:
                    rel = safe_relative(upload.filename)
                    dest = staged/Path(rel)
                    if dest.exists(): raise ImportProblem('Duplicate upload filenames would overwrite a recording companion.', 'duplicate_filename')
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with dest.open('wb') as out:
                        while chunk:=await upload.read(1024*1024):
                            total+=len(chunk)
                            if total>MAX_UPLOAD_BYTES: raise ImportProblem('Upload exceeds the 512 MB request limit. Use a bounded source export or the offline CLI.', 'preview_limit')
                            out.write(chunk)
                expand_archives(staged)
                # CPU/library parsing is isolated from the event loop.
                from starlette.concurrency import run_in_threadpool
                result = await run_in_threadpool(import_recording,staged,meta)
                return JSONResponse(result)
        except ImportProblem: raise
        except Exception as exc:
            # Avoid returning stack traces, server paths or private environment content.
            raise ImportProblem(f'The reader could not safely interpret this recording ({type(exc).__name__}). Check its required companions, metadata and supported variant.', 'reader_failed') from exc
        finally:
            for upload in files: await upload.close()

    @app.get('/')
    def index():
        return FileResponse(root/'index.html')

    @app.get('/{filename:path}')
    def static_file(filename: str):
        rel = safe_relative(filename)
        path = (root/Path(rel)).resolve()
        # Serve only frontend assets. Source, virtualenv, dotfiles and datasets are not web roots.
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() not in ('.html','.js','.css','.png','.svg','.woff','.woff2','.ico'):
            return JSONResponse({'error':{'code':'not_found','message':'No frontend asset at this path.'}},status_code=404)
        if path.parent != root and rel.parts[0] not in ('assets','public'):
            return JSONResponse({'error':{'code':'not_found','message':'No frontend asset at this path.'}},status_code=404)
        return FileResponse(path)
    return app


app = create_app()
