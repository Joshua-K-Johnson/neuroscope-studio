"""Adapters to MNE readers, with explicit limits around unsafe assumptions."""
from __future__ import annotations

from pathlib import Path
import math
import re
import warnings as pywarnings
import numpy as np

from ..common import check_array, modality_for, normalized_events, source_receipt, uniform_units, window, selection, require_choice
from ..errors import ImportProblem, require_module

READER_NAMES = {
    'fif': 'read_raw_fif', 'edf': 'read_raw_edf', 'bdf': 'read_raw_bdf',
    'brainvision': 'read_raw_brainvision', 'eeglab': 'read_raw_eeglab',
    'gdf': 'read_raw_gdf', 'neuroscan': 'read_raw_cnt', 'ant': 'read_raw_ant',
    'egi': 'read_raw_egi', 'ctf': 'read_raw_ctf', 'kit': 'read_raw_kit',
    'bti': 'read_raw_bti', 'curry': 'read_raw_curry', 'persyst': 'read_raw_persyst',
    'nihon': 'read_raw_nihon', 'nicolet': 'read_raw_nicolet', 'nedf': 'read_raw_nedf',
    'snirf': 'read_raw_snirf', 'nirx': 'read_raw_nirx', 'nsx': 'read_raw_nsx',
    'bci2000': 'read_raw_bci2k', 'eyelink': 'read_raw_eyelink',
    'fil': 'read_raw_fil', 'artemis123': 'read_raw_artemis123',
}

UNIT_NAMES = {-1: 'unknown', 0: '1', 1: 'm', 2: 'kg', 3: 's', 4: 'A', 5: 'K', 6: 'mol',
              7: 'rad', 8: 'sr', 9: 'cd', 10: 'mol/m^3', 101: 'Hz', 102: 'N', 103: 'Pa',
              104: 'J', 105: 'W', 106: 'C', 107: 'V', 108: 'F', 109: 'ohm', 110: 'S',
              111: 'Wb', 112: 'T', 113: 'H', 114: 'degC', 115: 'lm', 116: 'lx',
              117: 'V/m^2', 118: 's^2', 201: 'T/m', 202: 'A*m', 203: 'A*m/m^2',
              204: 'A*m/m^3', 210: 'pixel'}
FRAME_NAMES = {0: 'unknown', 1: 'device', 2: 'isotrak', 3: 'hpi', 4: 'head', 5: 'mri',
               6: 'mri_slice', 7: 'mri_display', 8: 'dicom_device', 9: 'imaging_device',
               2001: 'ctf_device', 2004: 'ctf_head', 2006: 'mni_tal', 2007: 'ras'}


def edf_header(path):
    """Only header inspection. MNE, not this code, decodes/calibrates signal samples."""
    p = Path(path)
    with p.open('rb') as f:
        header = f.read(256)
        if len(header) != 256:
            raise ImportProblem('Truncated EDF/BDF fixed header.')
        def numeric(a, b, integer=False):
            try: return (int if integer else float)(header[a:b].decode('ascii').strip())
            except (UnicodeError, ValueError) as exc: raise ImportProblem('Malformed EDF/BDF numeric header.') from exc
        n = numeric(252, 256, True)
        declared = numeric(184, 192, True)
        duration = numeric(244, 252)
        records = numeric(236, 244, True)
        reserved = header[192:236].decode('ascii', errors='replace').strip()
        if n < 1 or n > 1024 or declared != 256 + n * 256 or not math.isfinite(duration) or duration <= 0:
            raise ImportProblem('Invalid EDF/BDF signal count, header length or record duration.')
        if 'EDF+D' in reserved or 'BDF+D' in reserved:
            raise ImportProblem('Discontinuous EDF+/BDF+ is not decoded by this adapter: record TAL timing must be preserved. Use an EDF+D-aware converter; concatenating these records would invent continuity.', 'unsupported_variant')
        parts = f.read(n * 256)
        if len(parts) != n * 256:
            raise ImportProblem('Truncated EDF/BDF per-signal header.')
    labels = [parts[i*16:(i+1)*16].decode('latin1').strip() for i in range(n)]
    if len(set(labels)) != len(labels):
        raise ImportProblem('Duplicate EDF/BDF channel labels require a documented renaming policy before import.', 'ambiguous_channels')
    offset = n * (16 + 80 + 8 + 8 + 8 + 8 + 8 + 80)
    try: counts = [int(parts[offset+i*8:offset+(i+1)*8].decode('ascii').strip()) for i in range(n)]
    except (UnicodeError, ValueError) as exc: raise ImportProblem('Malformed EDF/BDF samples-per-record.') from exc
    if any(v <= 0 for v in counts):
        raise ImportProblem('EDF/BDF samples per record must be positive.')
    groups = {}
    for label, count in zip(labels, counts):
        if label.lower().endswith('annotations'):
            continue
        groups.setdefault(count, []).append(label)
    if not groups:
        raise ImportProblem('The file contains no sampled signal channels.')
    byte_width = 3 if p.suffix.lower() == '.bdf' else 2
    record_bytes = sum(counts) * byte_width
    remaining = p.stat().st_size - declared
    if remaining < 0 or remaining % record_bytes:
        raise ImportProblem('EDF/BDF sample bytes do not form complete data records. Truncated data are not silently shortened.')
    actual = remaining // record_bytes
    if records >= 0 and actual != records:
        raise ImportProblem(f'EDF/BDF declares {records} data records but contains {actual}; verify file completeness.')
    return {'groups': groups, 'duration': duration, 'labels': labels, 'counts': counts,
            'records': actual, 'reserved': reserved,
            'native_sampling_rates': {name: count/duration for name, count in zip(labels, counts) if not name.lower().endswith('annotations')}}


def _validate_brainvision_paths(path, root):
    text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
    # References are resolved only inside the staged upload tree.
    for key in ['DataFile', 'MarkerFile']:
        hit = re.search(r'^\s*'+key+r'\s*=\s*(.+)\s*$', text, re.M | re.I)
        if not hit: continue
        value = hit.group(1).strip().replace('\\', '/')
        if Path(value).is_absolute() or re.match(r'^[a-zA-Z]:', value):
            raise ImportProblem('BrainVision companion paths must be relative to the supplied header.', 'unsafe_companion')
        candidate = (Path(path).parent/value).resolve()
        if not candidate.is_relative_to(Path(root).resolve()):
            raise ImportProblem('A BrainVision companion path leaves the supplied recording folder.', 'unsafe_companion')
        if not candidate.is_file():
            raise ImportProblem(f'Missing BrainVision companion: {Path(value).name}. Select the header, data and marker files together.', 'missing_companion')


def _safe_companion(value, base, root, *, must_exist=True):
    """Resolve a source-declared path before a numerical reader follows it."""
    value = str(value).replace('\\', '/')
    if re.match(r'^[a-zA-Z]:', value):
        raise ImportProblem('A companion contains a machine-specific absolute path. Re-export with local relative references.', 'unsafe_companion')
    candidate = (Path(base)/value).resolve()
    if not candidate.is_relative_to(Path(root).resolve()):
        raise ImportProblem('A declared companion leaves the supplied recording folder.', 'unsafe_companion')
    if must_exist and not candidate.is_file():
        raise ImportProblem(f'Missing recording companion: {candidate.name}.', 'missing_companion')
    return candidate


def validate_companions(path, format_id, root):
    """Preflight known external-reference formats before waveform decoding."""
    p = Path(path)
    if format_id == 'brainvision':
        _validate_brainvision_paths(p, root)
    elif format_id == 'eeglab':
        with p.open('rb') as f: prefix = f.read(128)
        if prefix.startswith(b'\x89HDF') or b'MATLAB 7.3' in prefix:
            from .containers import guard_hdf5
            guard_hdf5(p)
        # Uses the same installed MNE header loader as the waveform reader.
        # This loads the .set structure only; it does not open a referenced .fdt.
        from mne.io.eeglab.eeglab import _check_load_mat
        try: header = _check_load_mat(p, None, preload=False)
        except Exception as exc:
            raise ImportProblem(f'EEGLAB header could not be inspected safely: {exc}', 'reader_rejected') from exc
        if isinstance(header.data, str):
            _safe_companion(header.data, p.parent, root)
    elif format_id == 'fif':
        from mne._fiff.open import fiff_open
        from mne.io.fiff.raw import _get_next_fname
        seen = set()
        current = p.resolve()
        while current is not None:
            current = _safe_companion(current, p.parent, root)
            if current in seen or len(seen)>=256:
                raise ImportProblem('Split FIF references form a cycle or exceed the segment limit.', 'unsafe_companion')
            seen.add(current)
            try:
                fid, tree, _ = fiff_open(current, preload=False)
                try: nxt = _get_next_fname(fid, current, tree)
                finally: fid.close()
            except ImportProblem: raise
            except Exception as exc:
                raise ImportProblem(f'FIF reference tree could not be inspected: {exc}', 'reader_rejected') from exc
            current = _safe_companion(nxt, current.parent, root) if nxt is not None else None
    elif format_id == 'persyst':
        text = p.read_text(encoding='latin1')
        hit = re.search(r'^\s*File\s*=\s*(.+)\s*$', text, re.M | re.I)
        if not hit: raise ImportProblem('Persyst header is missing its data File field.', 'missing_companion')
        _safe_companion(hit.group(1).strip(), p.parent, root)


def _check_snirf(path):
    from .containers import guard_hdf5
    guard_hdf5(path)
    h5py = require_module('h5py')
    with h5py.File(path, 'r') as f:
        nirs = [k for k in f.keys() if re.fullmatch(r'nirs\d*', k)]
        if len(nirs) != 1:
            raise ImportProblem('This SNIRF adapter requires one nirs measurement group. Multiple groups must be exported independently; the importer will not select the first silently.', 'unsupported_variant')
        blocks = [k for k in f[nirs[0]].keys() if re.fullmatch(r'data\d+', k)]
        if len(blocks) != 1:
            raise ImportProblem('This SNIRF adapter requires one data block. Multi-block recordings need a loss-aware SNIRF conversion.', 'unsupported_variant')
        block = f[nirs[0]][blocks[0]]
        measurement_groups = [x for x in block.keys() if re.fullmatch(r'measurementList\d+', x)]
        for name in measurement_groups:
            dtype = int(np.asarray(block[name]['dataType']).ravel()[0])
            if dtype not in (1, 99999):
                raise ImportProblem('This SNIRF adapter supports continuous-wave and supported processed hemoglobin data only, not frequency-domain/time-domain/DCS variants.', 'unsupported_variant')
        t = np.asarray(block['time']).reshape(-1)
        if len(t) > 2:
            from ..common import interval_metadata
            timing = interval_metadata(t)
            if not timing['regular_sampling']:
                raise ImportProblem('SNIRF contains irregular acquisition times. The MNE Raw representation would assume uniform timing; use a timestamp-preserving mapped export.', 'irregular_sampling')


def _channel_info(raw, metadata):
    types = raw.get_channel_types()
    supplied = metadata.get('channel_types')
    verified = supplied is not None or raw.__class__.__name__ == 'Raw'
    if supplied is not None:
        if isinstance(supplied, dict):
            if set(supplied) != set(raw.ch_names):
                raise ImportProblem('A channel_types mapping must specify every selected channel.', fields=['channel_types'])
            types = [str(supplied[name]) for name in raw.ch_names]
        elif isinstance(supplied, list) and len(supplied) == len(raw.ch_names):
            types = list(map(str, supplied))
        elif isinstance(supplied, str):
            types = [supplied] * len(raw.ch_names)
        else:
            raise ImportProblem('channel_types does not match the selected native channels.', fields=['channel_types'])
    units = []
    for kind, ch in zip(types, raw.info['chs']):
        unit = UNIT_NAMES.get(int(ch['unit']), f"FIFF unit {int(ch['unit'])}")
        if raw.__class__.__name__ in ('RawEDF', 'RawBDF'):
            original = (getattr(raw, '_orig_units', None) or {}).get(ch['ch_name'])
            if original:
                # MNE EDF scales voltage prefixes, while most other physical units
                # retain source numeric calibration even if FIFF type defaults to EEG.
                unit = 'V' if original in ('uV', 'µV', 'μV', 'mV', 'V') else original
        if kind in ('hbo', 'hbr'): unit = 'mol/L'
        if kind == 'fnirs_od': unit = '1'
        if kind == 'stim' and unit == 'V': unit = 'code'
        units.append(unit)
    coordinates = []
    frames = set()
    for ch in raw.info['chs']:
        loc = np.asarray(ch['loc'][:3], dtype=float)
        frame = FRAME_NAMES.get(int(ch['coord_frame']), str(int(ch['coord_frame'])))
        if np.isfinite(loc).all() and np.any(loc != 0) and frame != 'unknown':
            coordinates.append({'name': ch['ch_name'], 'xyz': loc.tolist(), 'unit': 'm', 'frame': frame})
            frames.add(frame)
    return types, units, coordinates or None, next(iter(frames)) if len(frames) == 1 else ('mixed' if frames else None), verified


def read(path, format_id, metadata, root):
    mne = require_module('mne')
    if format_id not in READER_NAMES:
        raise ImportProblem('No configured MNE adapter for this format.', 'unsupported_format')
    name = READER_NAMES[format_id]
    reader = getattr(mne.io, name, None)
    if reader is None:
        raise ImportProblem(f'Your MNE version has no {name}; update the optional scientific dependencies.', 'dependency_missing', status=424)
    kwargs = {'preload': False, 'verbose': 'ERROR'}
    receipt_extra = {}
    import_notes = []
    if format_id in ('edf', 'bdf'):
        header = edf_header(path)
        groups = header['groups']
        # MNE strips recognized type prefixes before applying include/exclude.
        # Use the installed reader's own prefix table, and reject normalized collisions.
        from mne.io.edf.edf import CH_TYPE_MAPPING
        def native_to_mne(label):
            parts = label.split(' ')
            return ' '.join(parts[1:]) if len(parts)>1 and parts[0].upper() in CH_TYPE_MAPPING else label
        normalized_labels = {label:native_to_mne(label) for label in header['labels']}
        if len(set(normalized_labels.values())) != len(normalized_labels):
            raise ImportProblem('EDF labels collide after the reader normalizes channel-type prefixes. Rename them explicitly in a documented derivative.', 'ambiguous_channels')
        options = [{'id': str(count), 'label': f'{count/header["duration"]:g} Hz — {len(labels)} channels',
                    'metadata': {'fs': count/header['duration'], 'channels': labels}} for count, labels in groups.items()]
        if len(options) > 1:
            need = require_choice(metadata, 'rate_group', options, 'The file contains different native sampling rates. Select one native-rate group. No implicit upsampling or dropping channels is allowed.')
            if need: return need
            selected_count = int(metadata['rate_group'])
            selected = groups[selected_count]
            kwargs['exclude'] = [normalized_labels[label] for count, labels in groups.items() if count != selected_count for label in labels]
            import_notes.append('Only the explicitly selected native-rate channel group is included. Other channels remain in the original file.')
        else:
            selected = next(iter(groups.values()))
        kwargs.update(infer_types=True, stim_channel=None)
        receipt_extra.update(native_sampling_rates=header['native_sampling_rates'], selected_channels=selected,
                             source_to_reader_labels=normalized_labels,
                             all_native_channel_count=sum(len(a) for a in groups.values()))
    validate_companions(path, format_id, root)
    if format_id == 'snirf': _check_snirf(path)
    if format_id == 'ctf': kwargs['system_clock'] = 'ignore'  # no default truncation at clock resets
    if format_id == 'kit': kwargs['stim'] = None  # no synthesized extra stimulus channel
    if format_id == 'nsx': kwargs['stim_channel'] = False
    if format_id == 'eyelink':
        kwargs.pop('preload')
        kwargs['apply_offsets'] = False
    if format_id == 'fif': kwargs['on_split_missing'] = 'raise'
    if format_id == 'nicolet':
        typ = metadata.get('channel_type')
        if typ not in ('eeg', 'seeg', 'ecog'):
            raise ImportProblem('Nicolet requires explicit channel_type: eeg, seeg or ecog.', 'metadata_required', fields=['channel_type'])
        kwargs['ch_type'] = typ
    if format_id == 'bti':
        config = Path(path).parent/'config'
        if not config.is_file():
            raise ImportProblem('BTI import needs its config companion in the same supplied folder.', 'missing_companion')
        kwargs.update(config_fname=config, head_shape_fname=(Path(path).parent/'hs_file' if (Path(path).parent/'hs_file').is_file() else None), rename_channels=False, sort_by_ch_name=False)
    try:
        with pywarnings.catch_warnings(record=True) as caught:
            pywarnings.simplefilter('always')
            raw = reader(str(path), **kwargs)
        import_notes.extend(str(w.message) for w in caught)
    except ImportError as exc:
        raise ImportProblem(f'The {format_id} reader needs an extra vendor/library dependency: {exc}', 'dependency_missing', status=424) from exc
    except Exception as exc:
        raise ImportProblem(f'{format_id} decoding failed: {exc}', 'reader_rejected') from exc
    try:
        if format_id in ('edf', 'bdf'):
            expected = header['native_sampling_rates'][selected[0]]
            if not math.isclose(expected, float(raw.info['sfreq']), rel_tol=1e-10):
                raise ImportProblem('The library changed the native sample rate. Import is blocked.', 'implicit_resampling')
        return serialize_raw(raw, path, metadata, root=root, format_id=format_id,
                             reader_name=f'mne.io.{name}', reader_version=mne.__version__,
                             import_notes=import_notes, receipt_extra=receipt_extra)
    finally:
        raw.close()


def serialize_raw(raw, path, metadata, *, root, format_id, reader_name, reader_version,
                  import_notes=None, receipt_extra=None):
    """Serialize an already-decoded MNE Raw without modifying or closing it."""
    import_notes = list(import_notes or [])
    receipt_extra = dict(receipt_extra or {})
    for filename in raw.filenames:
        if filename is not None and not Path(filename).resolve().is_relative_to(Path(root).resolve()):
            raise ImportProblem('A referenced data file is outside the supplied recording folder.', 'unsafe_companion')
    fs = float(raw.info['sfreq'])
    if not math.isfinite(fs) or fs <= 0:
        raise ImportProblem('The reader did not provide a valid native sampling rate.')
    types, units, coords, frame, verified = _channel_info(raw, metadata)
    start, stop, win = window(raw.n_times, fs, metadata, len(raw.ch_names))
    # get_data never applies a re-reference, whitening, filter, projection or ICA here.
    values = check_array(raw.get_data(start=start, stop=stop, reject_by_annotation=None))
    events = []
    for onset, duration, description in zip(raw.annotations.onset, raw.annotations.duration, raw.annotations.description):
        onset_relative = float(onset - raw.first_time)
        events.append({'time': onset_relative, 'duration': float(duration), 'label': str(description)})
    gap_events = [event for event in events if re.search(r'boundary|bad_acq_skip|bad.*gap|edge.*gap', event['label'], re.I)]
    warnings = list(dict.fromkeys(import_notes))
    if gap_events:
        warnings.append('The recording contains boundary/acquisition-gap annotations. Samples preserve the library representation (which can contain padding); cross-gap uniform-rate processing must remain disabled.')
    if not verified:
        warnings.append('Channel types include reader defaults/inference. Confirm them from acquisition documentation before type-specific processing.')
    if not coords:
        warnings.append('No measured sensor coordinates were provided. Channel labels are not substituted for measured locations.')
    if win['is_preview']:
        warnings.append('Returned data are an explicitly bounded, unresampled preview window of the source recording.')
    reference = {'kind': 'custom_or_applied' if int(raw.info.get('custom_ref_applied', 0)) else 'acquisition',
                 'name': None, 'detail': 'The original electrode reference cannot generally be recovered from sample values alone.'}
    meta = source_receipt(path, reader_name, reader_version, format=format_id,
                          reference=reference, coordinates=coords, coordinate_frame=frame,
                          geometry_source='file digitization' if coords else None,
                          original_units=getattr(raw, '_orig_units', None),
                          channel_types_verified=verified, channel_type_source='user mapping' if metadata.get('channel_types') else 'library reader',
                          regular_sampling=not bool(gap_events), gaps=gap_events,
                          gap_policy='preserve reader representation; do not process across gaps' if gap_events else 'no boundary annotations detected (not proof of uninterrupted acquisition)',
                          native_first_sample=int(raw.first_samp), native_first_time=float(raw.first_time),
                          bad_channels=list(raw.info['bads']), highpass_acquisition=float(raw.info['highpass']),
                          lowpass_acquisition=float(raw.info['lowpass']),
                          window=win, warnings=warnings,
                          time_origin={'kind': 'recording_relative', 'source_seconds': start/fs, 'source_sample': start},
                          **receipt_extra)
    return {'kind': 'timeseries', 'data': {'source': Path(path).name, 'type': modality_for(types),
            'fs': fs, 'channels': list(raw.ch_names), 'channel_types': types, 'channel_units': units,
            'units': uniform_units(units), 'values': values.tolist(), 'orientation': 'channels_first',
            'events': normalized_events(events, start/fs, stop/fs), 'synthetic': False, 'meta': meta}, 'warnings': warnings}

