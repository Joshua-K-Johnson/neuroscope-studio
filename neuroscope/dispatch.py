from __future__ import annotations

from pathlib import Path
import re
import struct

from .errors import ImportProblem
from .common import selection, require_choice
from .registry import CAPABILITIES

EXTENSIONS = {
    '.csv': 'table', '.tsv': 'table', '.txt': 'table', '.json': 'json',
    '.edf': 'edf', '.bdf': 'bdf', '.vhdr': 'brainvision', '.ahdr': 'brainvision',
    '.fif': 'fif', '.set': 'eeglab', '.gdf': 'gdf', '.cnt': 'cnt_ambiguous',
    '.sqd': 'kit', '.con': 'kit', '.cdt': 'curry', '.lay': 'persyst', '.data': 'nicolet',
    '.nedf': 'nedf', '.snirf': 'snirf', '.xdf': 'xdf', '.xdfz': 'xdf', '.nwb': 'nwb',
    '.h5': 'hdf5', '.hdf5': 'hdf5', '.mat': 'mat', '.npy': 'numpy', '.npz': 'numpy',
    '.nii': 'nifti', '.gii': 'gifti', '.mgh': 'other_volume', '.mgz': 'other_volume',
    '.mnc': 'other_volume', '.head': 'other_volume', '.trk': 'tractogram', '.tck': 'tractogram',
    '.dcm': 'dicom', '.dicom': 'dicom', '.asc': 'eyelink',
    **{f'.ns{i}': 'nsx' for i in range(1, 7)},
}
MNE_IDS = {'edf','bdf','brainvision','fif','eeglab','gdf','neuroscan','ant','egi','ctf','kit','bti',
           'curry','persyst','nihon','nicolet','nedf','snirf','nirx','nsx','bci2000','eyelink','fil','artemis123'}


def guess(path):
    p = Path(path)
    name = p.name.lower()
    if p.is_dir():
        return 'ctf' if name.endswith('.ds') else ('egi' if name.endswith('.mff') else None)
    if name.endswith('.fif.gz'): return 'fif'
    if name.endswith('.nii.gz'): return 'nifti'
    if name.endswith('.gii.gz'): return 'gifti'
    if p.suffix.lower() == '.hdr':
        with p.open('rb') as f: header = f.read(4)
        if len(header) == 4 and (struct.unpack('<i', header)[0] in (348, 540) or struct.unpack('>i', header)[0] in (348, 540)):
            return 'nifti'
        if p.with_suffix('.wl1').exists(): return 'nirx'
        return None
    kind = EXTENSIONS.get(p.suffix.lower())
    if kind: return kind
    with p.open('rb') as f: prefix = f.read(136)
    if prefix[128:132] == b'DICM': return 'dicom'
    if prefix.startswith(b'BCI2000V=') or (b'HeaderLen=' in prefix and b'SourceCh=' in prefix): return 'bci2000'
    return None


def entrypoints(root):
    root = Path(root)
    result = []
    bundles = [p for p in root.rglob('*') if p.is_dir() and p.name.lower().endswith(('.ds', '.mff'))]
    for p in bundles:
        if not any(other != p and other in p.parents for other in bundles): result.append((p, guess(p)))
    for p in sorted(root.rglob('*')):
        if not p.is_file() or any(bundle in p.parents for bundle in bundles): continue
        if p.name.startswith('.') or p.name == '__MACOSX': continue
        kind = guess(p)
        if kind: result.append((p, kind))
    # JSON/TSV may be sidecars: if a real scientific primary is present they must
    # not override it merely because they appear first in the upload list.
    primary = [(p, k) for p,k in result if k not in ('json','table')]
    if primary:
        result = primary
    return result


def import_recording(root, metadata=None):
    root = Path(root).resolve()
    metadata = metadata or {}
    if not isinstance(metadata, dict): raise ImportProblem('metadata must be a JSON object.')
    descriptors = list(root.rglob('dataset_description.json'))
    if descriptors or metadata.get('format') == 'bids':
        try: from .readers import bids
        except ImportError as exc:
            raise ImportProblem('A BIDS dataset was recognized but the BIDS adapter is unavailable. Full sidecar semantics cannot be inferred from binary files alone.', 'dependency_missing', status=424) from exc
        return bids.read(root, metadata)
    choices = entrypoints(root)
    fmt = metadata.get('format')
    explicit = metadata.get('entrypoint')
    if explicit is not None:
        candidate = (root/str(explicit)).resolve()
        if not candidate.is_relative_to(root) or not candidate.exists():
            raise ImportProblem('entrypoint must identify one of the supplied recording files.', 'invalid_selection')
        selected = [(p,k) for p,k in choices if p.resolve() == candidate]
        if selected: path, format_id = selected[0]
        elif fmt in MNE_IDS:
            path, format_id = candidate, fmt
        else:
            raise ImportProblem('This file is a companion or unsupported entrypoint. It is not interpreted as generic samples.', 'unsupported_format')
    else:
        if not choices:
            if fmt in MNE_IDS:
                options = [{'id': str(p.relative_to(root)), 'label': str(p.relative_to(root))} for p in root.rglob('*') if p.is_file()]
                return selection('entrypoint', options, 'Choose the vendor recording entrypoint; companion files are kept together.')
            raise ImportProblem('No supported primary recording was found. A listed filename extension does not guarantee a supported format/variant.', 'unsupported_format')
        dicoms = [(p,k) for p,k in choices if k == 'dicom']
        if len(dicoms) == len(choices):
            from .readers.dicom_io import read
            return read([p for p,k in dicoms], metadata)
        if len(choices) > 1:
            options = [{'id': str(p.relative_to(root)), 'label': str(p.relative_to(root)), 'metadata': {'format':k}} for p,k in choices]
            return selection('entrypoint', options, 'Select the primary recording. Multiple files may represent different recordings, not interchangeable channels.')
        path, format_id = choices[0]
    if format_id == 'cnt_ambiguous':
        opts = [{'id':'neuroscan','label':'Neuroscan CNT'}, {'id':'ant','label':'ANT Neuro CNT'}]
        need = require_choice(metadata, 'format', opts, 'The .cnt extension is used by incompatible vendor formats. Choose the acquisition system.')
        if need: return need
        format_id = metadata['format']
    if fmt in MNE_IDS and format_id not in MNE_IDS:
        format_id = fmt
    if format_id in {'gdf','nsx','eyelink'}:
        item = next(c for c in CAPABILITIES if c['id']==format_id)
        raise ImportProblem(item['limitations']+' This adapter is intentionally blocked pending the stated audit.', 'unsupported_variant')
    if format_id in MNE_IDS:
        if metadata.get('variant') in ('epochs','evoked') or re.search(r'[-_](epo|ave)\.fif(?:\.gz)?$', path.name, re.I):
            from .readers.mne_structured import read
            return read(path, format_id, metadata, root)
        from .readers.mne_io import read
        return read(path, format_id, metadata, root)
    if format_id == 'table':
        from .readers.tables import read_table
        return read_table(path, metadata)
    if format_id == 'json':
        from .readers.tables import read_json
        return read_json(path, metadata)
    if format_id in ('nifti','other_volume','gifti'):
        from .readers.images import read
        return read(path, metadata)
    if format_id == 'tractogram':
        from .readers.images import read_tractogram
        return read_tractogram(path, metadata)
    if format_id == 'dicom':
        from .readers.dicom_io import read
        return read([p for p,k in choices if k=='dicom'], metadata)
    if format_id == 'nwb':
        from .readers.nwb_io import read
        return read(path, metadata)
    if format_id in ('mat','hdf5','numpy','xdf'):
        from .readers import containers
        return getattr(containers, 'read_'+format_id)(path, metadata)
    raise ImportProblem('No interpreter is registered for this format.', 'unsupported_format')
