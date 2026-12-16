"""Typed container adapters. A file extension never supplies missing semantics."""
from __future__ import annotations

from pathlib import Path
import math
import zipfile
import numpy as np

from ..errors import ImportProblem, require_module
from ..common import (mapped_array, timestamped_array, selection, require_choice, positive,
                      window, normalized_events, source_receipt, MAX_POINTS, interval_metadata)


def guard_hdf5(path):
    """Reject external/virtual storage before any high-level library follows it."""
    h5py = require_module('h5py')
    visited = set()
    with h5py.File(path, 'r') as f:
        def walk(group, depth=0):
            if depth > 32 or len(visited) > 10000:
                raise ImportProblem('HDF5 object graph exceeds the local inspection limit.', 'preview_limit')
            address = h5py.h5o.get_info(group.id).addr
            if address in visited: return
            visited.add(address)
            for name in group:
                link = group.get(name, getlink=True)
                if isinstance(link, h5py.ExternalLink):
                    raise ImportProblem('External HDF5 links are not followed. Provide a self-contained, validated export.', 'unsafe_companion')
                obj = group.get(name)
                if obj is None: raise ImportProblem('Dangling HDF5 link; the recording is not self-contained.')
                if isinstance(obj, h5py.Dataset):
                    if obj.is_virtual or obj.external:
                        raise ImportProblem('Virtual/external HDF5 dataset storage is disabled for uploads.', 'unsafe_companion')
                elif isinstance(obj, h5py.Group):
                    walk(obj, depth+1)
        walk(f)


def _mapped_subset(dataset, metadata, path, reader, version, *, transpose_storage=False, extra=None):
    shape = tuple(dataset.shape[::-1] if transpose_storage else dataset.shape)
    if len(shape) != 2:
        raise ImportProblem('This mapped-array view accepts an explicitly declared 2-D array. Epoch/trial/image/spike containers need their own typed reader.', 'unsupported_variant')
    layout = metadata.get('layout', metadata.get('orientation'))
    if layout not in ('samples_first', 'channels_first'):
        raise ImportProblem('Specify layout=channels_first or samples_first.', 'metadata_required', fields=['layout'])
    fs = positive(metadata.get('fs'), 'fs')
    nch = shape[0] if layout == 'channels_first' else shape[1]
    ns = shape[1] if layout == 'channels_first' else shape[0]
    start, stop, receipt_window = window(ns, fs, metadata, nch)
    sl = (slice(None), slice(start, stop)) if layout == 'channels_first' else (slice(start, stop), slice(None))
    selected = np.asarray(dataset[sl[::-1] if transpose_storage else sl])
    if transpose_storage: selected = selected.T
    local_meta = {**metadata, 'start': 0, 'seconds': (stop-start)/fs,
                  'events': normalized_events(metadata.get('events', []), start/fs, stop/fs)}
    out = mapped_array(selected, local_meta, path, reader=reader, version=version, extra=extra)
    out['data']['meta']['window'] = receipt_window
    out['data']['meta']['time_origin'] = {'kind': 'sample_index', 'source_sample': start, 'source_seconds': start/fs}
    if receipt_window['is_preview']:
        out['warnings'].append('Only the stated slice of the named array was decoded; full-file numerical validation was not performed.')
    out['data']['meta']['warnings'] = out['warnings']
    return out


def read_hdf5(path, metadata, *, matlab=False):
    h5py = require_module('h5py')
    guard_hdf5(path)
    with h5py.File(path, 'r') as f:
        datasets = []
        def visit(name, obj):
            if isinstance(obj, h5py.Dataset):
                datasets.append({'id': name, 'label': f'{name} — {obj.shape} ({obj.dtype})',
                                 'metadata': {'shape': list(obj.shape), 'dtype': str(obj.dtype),
                                              'matlab_class': _decode(obj.attrs.get('MATLAB_class', ''))}})
        f.visititems(visit)
        if not datasets: raise ImportProblem('No HDF5 datasets were found.')
        key = metadata.get('dataset', metadata.get('variable'))
        if key is None:
            return selection('dataset', datasets[:500], 'Select a dataset explicitly, then supply its axes, sample rate, units and modality. HDF5 is a container, not an EEG schema.')
        if key not in {d['id'] for d in datasets}:
            raise ImportProblem('The selected HDF5 dataset was not discovered in the file.', 'invalid_selection')
        ds = f[key]
        if ds.dtype.kind not in 'biuf':
            raise ImportProblem('Selected HDF5 dataset is not real numeric samples. References/strings/complex values require their schema-specific reader.', 'unsupported_variant')
        matlab_storage = bool(matlab and ds.attrs.get('MATLAB_class') is not None)
        return _mapped_subset(ds, metadata, path, 'h5py explicit dataset mapping', h5py.__version__,
                              transpose_storage=matlab_storage,
                              extra={'dataset': key, 'storage_shape': list(ds.shape), 'MATLAB_axes_restored': matlab_storage})


def read_mat(path, metadata):
    with Path(path).open('rb') as f: prefix = f.read(128)
    if prefix.startswith(b'\x89HDF') or b'MATLAB 7.3' in prefix:
        return read_hdf5(path, metadata, matlab=True)
    scipy = require_module('scipy')
    from scipy.io import whosmat, loadmat
    try: variables = whosmat(str(path))
    except Exception as exc: raise ImportProblem(f'MAT header could not be decoded: {exc}', 'reader_rejected') from exc
    options = [{'id': name, 'label': f'{name} — {shape} ({kind})', 'metadata': {'shape': list(shape), 'class': kind}} for name, shape, kind in variables]
    key = metadata.get('variable', metadata.get('dataset'))
    if key is None:
        return selection('variable', options, 'Select a MAT variable. Cell arrays/structures do not specify a unique recording; supply sample axes, sample rate, units and modality.')
    match = [x for x in variables if x[0] == key]
    if not match: raise ImportProblem('MAT variable was not found.', 'invalid_selection')
    if match[0][2] not in ('double', 'single', 'int8', 'uint8', 'int16', 'uint16', 'int32', 'uint32', 'int64', 'uint64', 'logical'):
        raise ImportProblem('MAT structures/cells need an explicit schema adapter; they are not guessed to contain EEG.', 'unsupported_variant')
    if np.prod(match[0][1]) > 20_000_000:
        raise ImportProblem('The selected MAT variable is above the 20-million-value materialization limit. Export a bounded array first.', 'preview_limit')
    try: array = loadmat(str(path), variable_names=[key], verify_compressed_data_integrity=True)[key]
    except Exception as exc: raise ImportProblem(f'MAT variable decoding failed: {exc}', 'reader_rejected') from exc
    return _mapped_subset(array, metadata, path, 'scipy.io.loadmat explicit mapping', scipy.__version__, extra={'variable': key})


def read_numpy(path, metadata):
    p = Path(path)
    if p.suffix.lower() == '.npz':
        with zipfile.ZipFile(p) as z:
            if sum(i.file_size for i in z.infolist()) > 256*1024*1024:
                raise ImportProblem('Uncompressed NPZ arrays exceed the local materialization limit.', 'preview_limit')
        try:
            with np.load(p, allow_pickle=False) as pack:
                options = []
                for name in pack.files:
                    try: arr = pack[name]
                    except ValueError:
                        options.append({'id': name, 'label': f'{name} — object/pickle array (not allowed)', 'metadata': {'blocked': True}})
                    else:
                        options.append({'id': name, 'label': f'{name} — {arr.shape} ({arr.dtype})', 'metadata': {'shape': list(arr.shape)}})
                key = metadata.get('variable', metadata.get('dataset'))
                if key is None: return selection('variable', options, 'Choose a NumPy array and supply its physical interpretation. Pickled/object arrays are never executed.')
                if key not in pack.files: raise ImportProblem('NPZ array key not found.', 'invalid_selection')
                return _mapped_subset(pack[key], metadata, p, 'numpy.load allow_pickle=False', np.__version__, extra={'variable': key})
        except ValueError as exc:
            raise ImportProblem('Object/pickled NumPy arrays are rejected. Convert trusted source data to explicit numeric arrays and metadata outside this importer.', 'unsafe_pickle') from exc
    try: array = np.load(p, allow_pickle=False, mmap_mode='r')
    except ValueError as exc:
        raise ImportProblem('Object/pickled NumPy arrays are rejected; no code will be loaded from a data file.', 'unsafe_pickle') from exc
    return _mapped_subset(array, metadata, p, 'numpy.load allow_pickle=False', np.__version__)


def _decode(value):
    return value.decode('utf-8', errors='replace') if isinstance(value, bytes) else str(value)


def _xdf_info(stream):
    info = stream['info']
    def first(key, default=''):
        v = info.get(key, [default])
        return v[0] if isinstance(v, list) else v
    return {'id': str(first('stream_id')), 'name': str(first('name')), 'type': str(first('type')),
            'nominal_fs': float(first('nominal_srate', 0) or 0), 'channel_count': int(first('channel_count', 0)),
            'samples': len(stream['time_stamps']), 'channel_format': str(first('channel_format'))}


def read_xdf(path, metadata):
    pyxdf = require_module('pyxdf')
    corrected = metadata.get('clock_correction', False)
    if not isinstance(corrected, bool): raise ImportProblem('clock_correction must be a JSON boolean.')
    try:
        streams, header = pyxdf.load_xdf(str(path), synchronize_clocks=corrected,
                                       handle_clock_resets=corrected, dejitter_timestamps=False)
    except Exception as exc: raise ImportProblem(f'XDF parsing failed: {exc}', 'reader_rejected') from exc
    if not streams: raise ImportProblem('No streams in XDF.')
    summaries = [_xdf_info(s) for s in streams]
    # A few XDF producers omit stream_id in XML; retain a deterministic container index.
    for i, entry in enumerate(summaries):
        if not entry['id']: entry['id'] = str(i)
    if len({x['id'] for x in summaries}) != len(summaries):
        for i, entry in enumerate(summaries): entry['id'] = str(i)
    options = [{'id': x['id'], 'label': f"{x['name']} · {x['type']} · {x['channel_count']} channels · {x['nominal_fs']:g} Hz", 'metadata': x} for x in summaries]
    if len(options) > 1 or metadata.get('stream_id') is not None:
        need = require_choice(metadata, 'stream_id', options, 'Select an XDF stream explicitly. Streams can have different clocks, units, nominal rates and signal types; they are not concatenated.')
        if need: return need
        index = next(i for i, x in enumerate(summaries) if x['id'] == str(metadata['stream_id']))
    else: index = 0
    stream = streams[index]
    summary = summaries[index]
    times = np.asarray(stream['time_stamps'], dtype=float)
    info = stream['info']
    clock_meta = {'clock_synchronization_applied': corrected, 'clock_reset_handling_applied': corrected,
                  'dejitter_applied': False, 'clock_offsets_count': len(stream.get('clock_times', [])),
                  'clock_times': np.asarray(stream.get('clock_times', [])).tolist(),
                  'clock_values': np.asarray(stream.get('clock_values', [])).tolist(),
                  'all_streams': summaries, 'selected_stream_id': summary['id']}
    values = np.asarray(stream['time_series'])
    if not len(times): raise ImportProblem('Selected XDF stream has no samples.')
    if summary['channel_format'] == 'string' or values.dtype.kind in 'USO':
        if values.ndim == 1: values = values[:, None]
        n = min(len(times), 5000)
        events = [{'time': float(times[i]-times[0]), 'label': ' | '.join(map(str, values[i])), 'duration': 0} for i in range(n)]
        return {'kind': 'events', 'events': events,
                'meta': source_receipt(path, 'pyxdf.load_xdf', pyxdf.__version__, format='XDF markers',
                                      time_origin={'kind': 'LSL clock', 'source_timestamp_seconds': float(times[0])},
                                      regular_sampling=False, returned_events=n, source_events=len(times), is_preview=n<len(times), **clock_meta),
                'warnings': ['Markers retain the selected stream clock. They have not been silently aligned to a different physiological stream.']}
    if values.ndim == 1: values = values[:, None]
    if values.ndim != 2: raise ImportProblem('XDF numeric samples must be a sample-by-channel matrix.')
    description = info.get('desc', [{}])
    channel_details = []
    try: channel_details = description[0]['channels'][0]['channel']
    except (KeyError, IndexError, TypeError): pass
    merged = dict(metadata)
    if channel_details and len(channel_details) == values.shape[1]:
        def field(name, fallback): return [str(d.get(name, [fallback])[0]) for d in channel_details]
        labels, units, types = field('label', ''), field('unit', ''), field('type', '')
        if all(labels): merged.setdefault('channels', labels)
        if all(units): merged.setdefault('channel_units', units)
        if all(types): merged.setdefault('channel_types', types)
    if 'channel_types' not in merged and summary['type']:
        merged.setdefault('modality', summary['type'])
    nominal = summary['nominal_fs'] if summary['nominal_fs'] > 0 else None
    result = timestamped_array(values.T, times, merged, path, reader='pyxdf.load_xdf', version=pyxdf.__version__,
                               nominal_fs=nominal, extra={'stream': summary, **clock_meta})
    if not corrected:
        result['warnings'].append('Source XDF timestamps were retained without clock synchronization or dejittering. Cross-stream alignment is not assumed.')
    result['data']['meta']['warnings'] = result['warnings']
    return result
