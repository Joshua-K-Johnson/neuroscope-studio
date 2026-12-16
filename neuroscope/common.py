from __future__ import annotations

import math
from pathlib import Path
import numpy as np

from .errors import ImportProblem

MAX_POINTS = 1_000_000
DEFAULT_SECONDS = 20.0
MAX_CHANNELS = 1024


def positive(value, name):
    if isinstance(value, bool):
        raise ImportProblem(f'{name} must be a positive finite number.', fields=[name])
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ImportProblem(f'{name} must be supplied as a positive finite number.', 'metadata_required', fields=[name]) from exc
    if not math.isfinite(result) or result <= 0:
        raise ImportProblem(f'{name} must be a positive finite number.', fields=[name])
    return result


def window(n_samples, fs, metadata, n_channels=1):
    """Explicit unresampled sample window. All limits are disclosed in the receipt."""
    start_seconds = float(metadata.get('start', 0))
    seconds = positive(metadata.get('seconds', DEFAULT_SECONDS), 'seconds')
    if not math.isfinite(start_seconds) or start_seconds < 0:
        raise ImportProblem('start must be a non-negative finite number.', fields=['start'])
    start = int(math.floor(start_seconds * fs))
    if start >= n_samples:
        raise ImportProblem('The requested start falls after the last recorded sample.', fields=['start'])
    cap = max(1, MAX_POINTS // max(1, n_channels))
    requested = max(1, int(math.ceil(seconds * fs)))
    stop = min(n_samples, start + requested, start + cap)
    return start, stop, {
        'sample_start': start, 'sample_stop': stop, 'source_samples': int(n_samples),
        'start_seconds': start / fs, 'returned_seconds': (stop - start) / fs,
        'requested_seconds': seconds, 'returned_samples': stop - start,
        'is_preview': start > 0 or stop < n_samples,
        'bounded_by_point_limit': stop - start < min(n_samples - start, requested),
        'sample_rate_changed': False,
    }


def check_array(a, *, ndim=2):
    a = np.asarray(a)
    if a.ndim != ndim:
        raise ImportProblem(f'Expected {ndim} dimensions, got shape {a.shape}. Specify an explicit supported layout; dimensions are never guessed.')
    if a.dtype.kind not in 'biuf':
        raise ImportProblem('Only real numeric data are accepted for a signal matrix. Complex, text, and object arrays need a domain-specific reader.')
    if not a.size:
        raise ImportProblem('The selected data array is empty.')
    if not np.isfinite(a).all():
        raise ImportProblem('The selected data contain NaN or infinite values. Missing samples must be represented by an explicit gap/timing policy, not replaced with zero.')
    return a


def channel_metadata(metadata, count, *, default_type=None, default_units=None):
    names = metadata.get('channels')
    if names is None:
        names = [f'CH{i + 1}' for i in range(count)]
        generated = True
    else:
        generated = False
    if not isinstance(names, list) or len(names) != count or any(not isinstance(x, str) or not x.strip() for x in names):
        raise ImportProblem(f'channels must be a list of {count} nonempty strings.', fields=['channels'])
    if len(set(names)) != len(names):
        raise ImportProblem('Channel labels must be unique; duplicate names cannot identify a channel unambiguously.', fields=['channels'])
    units = metadata.get('channel_units', metadata.get('units', default_units))
    if units is None:
        raise ImportProblem('Signal units are missing. Supply units or channel_units; arbitrary numbers are not assumed to be microvolts.', 'metadata_required', fields=['units'])
    if isinstance(units, str):
        units = [units] * count
    if not isinstance(units, list) or len(units) != count or any(not isinstance(x, str) or not x.strip() for x in units):
        raise ImportProblem(f'units must be a string, or channel_units must contain {count} unit strings.', fields=['units'])
    types = metadata.get('channel_types', default_type)
    if types is None:
        modality = metadata.get('modality')
        if not isinstance(modality, str) or not modality:
            raise ImportProblem('Specify the recording modality or channel_types. Generic arrays are never labeled EEG automatically.', 'metadata_required', fields=['modality'])
        types = modality.lower()
    if isinstance(types, str):
        types = [types] * count
    if not isinstance(types, list) or len(types) != count or any(not isinstance(x, str) or not x for x in types):
        raise ImportProblem(f'channel_types must contain {count} strings.', fields=['channel_types'])
    return names, types, units, generated


def uniform_units(units):
    return units[0] if len(set(units)) == 1 else 'per-channel'


def modality_for(types):
    types = set(types)
    if types and types <= {'eeg'}: return 'EEG'
    if types and types <= {'ecog', 'seeg', 'dbs'}: return 'iEEG'
    if types and types <= {'mag', 'grad', 'ref_meg'}: return 'MEG'
    if types and all(t.startswith('fnirs') or t in {'hbo', 'hbr'} for t in types): return 'fNIRS'
    if len(types) == 1:
        return {'ecg': 'ECG', 'emg': 'EMG', 'eog': 'EOG', 'eda': 'EDA', 'ppg': 'PPG', 'resp': 'Respiration'}.get(next(iter(types)), 'Physiology')
    return 'Multimodal'


def normalized_events(events, preview_start=0.0, preview_stop=None):
    result = []
    for event in events or []:
        if not isinstance(event, dict):
            raise ImportProblem('Each event must be an object with time (seconds) and label.')
        try:
            t = float(event['time'])
            duration = float(event.get('duration', 0))
        except (KeyError, ValueError, TypeError) as exc:
            raise ImportProblem('Events require finite time and duration in seconds.') from exc
        if not math.isfinite(t) or not math.isfinite(duration) or duration < 0:
            raise ImportProblem('Event time and duration must be finite; duration cannot be negative.')
        if t + duration < preview_start or (preview_stop is not None and t >= preview_stop):
            continue
        result.append({'time': t - preview_start, 'duration': duration, 'label': str(event.get('label', 'event'))})
    return result


def selection(field, options, reason, warnings=None):
    return {'kind': 'selection', 'selection': {'field': field, 'reason': reason, 'options': options}, 'warnings': warnings or []}


def require_choice(metadata, field, options, reason):
    value = metadata.get(field)
    if value is None:
        return selection(field, options, reason)
    valid = {str(o['id']) for o in options}
    if str(value) not in valid:
        raise ImportProblem(f'{field} does not match a discovered choice.', 'invalid_selection', fields=[field])
    return None


def relative_name(path, root):
    return Path(path).relative_to(root).as_posix()


def source_receipt(path, reader, version, **extra):
    import hashlib
    p = Path(path)
    digest = None
    if p.is_file():
        h = hashlib.sha256()
        with p.open('rb') as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                h.update(chunk)
        digest = h.hexdigest()
    return {'source': p.name, 'reader': reader, 'reader_version': str(version), 'source_sha256': digest,
            'preprocessing_applied': [], 'reference': None, 'coordinates': None, 'coordinate_frame': None,
            'regular_sampling': True, **extra}


def interval_metadata(timestamps, nominal_fs=None):
    t = np.asarray(timestamps, dtype=float)
    if t.ndim != 1 or not len(t) or not np.isfinite(t).all():
        raise ImportProblem('Timestamps must be a finite one-dimensional array.')
    if len(t) > 1 and (np.diff(t) <= 0).any():
        raise ImportProblem('Duplicate or decreasing timestamps require a documented stream repair policy. This importer does not reorder or drop samples.')
    if len(t) < 2:
        return {'regular_sampling': False, 'effective_fs': None, 'nominal_fs': nominal_fs, 'max_interval_seconds': None}
    dt = np.diff(t)
    med = float(np.median(dt))
    # This tight tolerance prevents regularizing missing samples into fake uniform data.
    regular = bool(np.allclose(dt, med, rtol=1e-4, atol=max(1e-9, med * 1e-5)))
    if nominal_fs is not None and nominal_fs > 0:
        regular = regular and bool(np.isclose(med, 1 / nominal_fs, rtol=1e-3))
    return {'regular_sampling': regular, 'effective_fs': 1 / med,
            'nominal_fs': nominal_fs, 'max_interval_seconds': float(dt.max()),
            'min_interval_seconds': float(dt.min()), 'gaps_above_1_5_median': int(np.count_nonzero(dt > med * 1.5))}


def mapped_array(matrix, metadata, path, *, reader, version, extra=None):
    """Decode an explicitly mapped generic array, without guessing its meaning."""
    matrix = check_array(matrix)
    layout = metadata.get('layout', metadata.get('orientation'))
    if layout not in ('samples_first', 'channels_first'):
        raise ImportProblem('Specify layout as samples_first or channels_first.', 'metadata_required', fields=['layout'])
    values = matrix.T if layout == 'samples_first' else matrix
    if values.shape[0] > MAX_CHANNELS:
        raise ImportProblem(f'{values.shape[0]} channels exceed the current preview limit ({MAX_CHANNELS}). Select an explicit subset offline.')
    fs = positive(metadata.get('fs'), 'fs')
    channels, types, units, generated = channel_metadata(metadata, values.shape[0])
    start, stop, win = window(values.shape[1], fs, metadata, values.shape[0])
    warnings = ['Generic-array semantics (units, axes, channel types and sample rate) were explicitly supplied by the user; verify them against acquisition metadata.']
    if generated:
        warnings.append('CH labels are generated identifiers, not sensor positions.')
    if win['is_preview']:
        warnings.append('Only the disclosed sample window is returned. No downsampling or preprocessing was applied.')
    meta = source_receipt(path, reader, version, format=Path(path).suffix.lstrip('.').upper(),
                          window=win, semantic_mapping='user-specified',
                          time_origin={'kind': 'sample_index', 'source_sample': start, 'source_seconds': start/fs},
                          warnings=warnings, **(extra or {}))
    return {'kind': 'timeseries', 'data': {
        'source': Path(path).name, 'type': metadata.get('modality', modality_for(types)), 'fs': fs,
        'channels': channels, 'channel_types': types, 'channel_units': units, 'units': uniform_units(units),
        'values': values[:, start:stop].astype(float).tolist(), 'orientation': 'channels_first',
        'events': normalized_events(metadata.get('events', []), start/fs, stop/fs),
        'synthetic': False, 'meta': meta}, 'warnings': warnings}


def timestamped_array(matrix, timestamps, metadata, path, *, reader, version, extra=None, nominal_fs=None):
    """Preserve a timestamped stream, including gaps and irregular intervals."""
    values = check_array(matrix)
    if values.shape[0] > MAX_CHANNELS:
        raise ImportProblem('Too many channels for the local JSON preview.')
    times = np.asarray(timestamps, dtype=float)
    if times.shape != (values.shape[1],):
        raise ImportProblem('Timestamp count does not match the number of samples.')
    timing = interval_metadata(times, nominal_fs)
    fs = timing['effective_fs'] if timing['regular_sampling'] else nominal_fs
    channels, types, units, generated = channel_metadata(metadata, values.shape[0])
    start_seconds = float(metadata.get('start', 0))
    seconds = positive(metadata.get('seconds', DEFAULT_SECONDS), 'seconds')
    if not math.isfinite(start_seconds) or start_seconds < 0: raise ImportProblem('start must be nonnegative.')
    source_origin = float(times[0])
    start = int(np.searchsorted(times, source_origin+start_seconds, side='left'))
    stop = min(int(np.searchsorted(times, source_origin+start_seconds+seconds, side='left')), start + max(1, MAX_POINTS//values.shape[0]))
    if start >= len(times) or stop <= start:
        raise ImportProblem('No timestamped samples in the selected interval.')
    chosen_times = times[start:stop]
    t0 = float(chosen_times[0])
    warnings = []
    if not timing['regular_sampling']:
        warnings.append('Timestamp intervals are irregular or contain gaps. No interpolation, dropped samples or timing regularization was applied; uniform-rate spectral/ERP processing must stay disabled.')
    if generated:
        warnings.append('Generated channel identifiers do not establish sensor geometry.')
    if start > 0 or stop < len(times):
        warnings.append('The returned timestamped stream is an explicitly bounded preview.')
    meta = source_receipt(path, reader, version, format=Path(path).suffix.lstrip('.').upper(),
                          **timing, time_origin={'kind': 'source_clock', 'first_source_timestamp_seconds': source_origin, 'preview_origin_seconds': t0},
                          timestamp_unit='s', window={'sample_start': start, 'sample_stop': stop,
                          'source_samples': len(times), 'start_seconds': t0-source_origin,
                          'returned_samples': stop-start, 'is_preview': start>0 or stop<len(times),
                          'sample_rate_changed': False}, warnings=warnings, **(extra or {}))
    return {'kind': 'timeseries', 'data': {'source': Path(path).name, 'type': metadata.get('modality', modality_for(types)),
            'fs': fs, 'channels': channels, 'channel_types': types, 'channel_units': units,
            'units': uniform_units(units), 'values': values[:, start:stop].astype(float).tolist(),
            'timestamps': (chosen_times-t0).tolist(), 'source_timestamps': chosen_times.tolist(),
            'orientation': 'channels_first', 'events': normalized_events(metadata.get('events', []), t0-source_origin,
                float(chosen_times[-1]-source_origin)+1e-12), 'synthetic': False, 'meta': meta}, 'warnings': warnings}
