from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

from . import __version__
from .errors import ImportProblem


def main():
    parser = argparse.ArgumentParser(prog='neuroscope',description='Local scientific reader; no cloud uploads or assumed universal format support.')
    parser.add_argument('--version',action='version',version=__version__)
    sub = parser.add_subparsers(dest='command',required=True)
    serve = sub.add_parser('serve',help='Serve the existing interface and scientific API on loopback.')
    serve.add_argument('--port',type=int,default=8766)
    serve.add_argument('--allow-origin',action='append',default=[],help='Explicit exact website origin for optional CORS; local same-origin use needs none.')
    convert = sub.add_parser('convert',help='Interpret a file/bundle into typed NeuroScope JSON.')
    convert.add_argument('input',type=Path)
    convert.add_argument('--output',type=Path,required=True)
    convert.add_argument('--metadata',default='{}',help='JSON object, or @path-to-json. Example: {"fs":250,"units":"V","modality":"EEG","layout":"channels_first"}')
    sub.add_parser('capabilities',help='Show implemented readers, dependencies and explicit coverage gaps.')
    args = parser.parse_args()
    if args.command=='serve':
        import uvicorn
        from .server import create_app
        if args.port<1024 or args.port>65535: parser.error('Choose a nonprivileged port between 1024 and 65535.')
        uvicorn.run(create_app(allow_origins=args.allow_origin),host='127.0.0.1',port=args.port,log_level='info')
        return
    if args.command=='capabilities':
        from .registry import capabilities
        print(json.dumps(capabilities(),indent=2)); return
    from .dispatch import import_recording
    from .server import expand_archives
    try:
        raw = Path(args.metadata[1:]).read_text() if args.metadata.startswith('@') else args.metadata
        metadata = json.loads(raw)
        p = args.input.resolve()
        if not p.exists(): raise ImportProblem('Input does not exist.')
        if p.is_dir():
            # A supplied directory is the explicit input trust boundary. No need to copy it.
            root = p.parent if p.name.lower().endswith(('.ds','.mff')) else p
            if root!=p: metadata.setdefault('entrypoint',p.name)
            result = import_recording(root,metadata)
        elif p.suffix.lower()=='.zip':
            with tempfile.TemporaryDirectory(prefix='neuroscope-cli-') as tmp:
                staged = Path(tmp)
                shutil.copyfile(p,staged/p.name)
                expand_archives(staged)
                result = import_recording(staged,metadata)
        else:
            # Keep neighboring companion files accessible; exact source entrypoint is explicit.
            metadata.setdefault('entrypoint',p.name)
            result = import_recording(p.parent,metadata)
        args.output.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        print(f'Wrote {args.output} ({result["kind"]}); inspect the import receipt and any selection/limitations.')
    except ImportProblem as exc:
        print(json.dumps(exc.payload(),ensure_ascii=False),file=sys.stderr)
        raise SystemExit(2)


if __name__=='__main__': main()
