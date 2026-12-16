from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import numpy as np

from ..common import mapped_array, timestamped_array, positive
from ..errors import ImportProblem

TIME_COLUMNS = {'time_s': 's', 'time_ms': 'ms', 'time_us': 'us', 'time_ns': 'ns', 'seconds': 's', 'milliseconds': 'ms'}
TIME_FACTORS = {'s': 1., 'sec': 1., 'seconds': 1., 'ms': .001, 'us': .000001, 'ns': .000000001}


def _limited_text(path):
    p = Path(path)
    if p.stat().st_size > 64 * 1024 * 1024:
        raise ImportProblem('Text input is above the 64 MB local parser limit. Use a bounded, documented export or a binary reader.', 'preview_limit')
    try: return p.read_text(encoding='utf-8-sig')
    except UnicodeError as exc: raise ImportProblem('This table must use UTF-8 text; the file is not treated as raw numbers.') from exc


def read_table(path, metadata):
    text = _limited_text(path)
    delimiter = metadata.get('delimiter', '\t' if Path(path).suffix.lower() == '.tsv' else ',')
    if delimiter not in (',', '\t', ';'):
        raise ImportProblem('Supported explicit table delimiters: comma, tab or semicolon.')
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not rows or len(rows) < 2:
        raise ImportProblem('A table requires a channel-name header and at least one numeric sample row.')
    labels = rows[0]
    if not all(x.strip() for x in labels) or len(set(labels)) != len(labels):
        raise ImportProblem('Table header labels must be nonempty and unique.')
    if all(_numeric(x) for x in labels):
        raise ImportProblem('A table needs a channel-name header. Headerless numeric data require an explicitly mapped array export.', 'metadata_required', fields=['channels'])
    time_name = metadata.get('time_column')
    if time_name is None:
        discovered = [n for n in labels if n.lower() in TIME_COLUMNS or n.lower() in ('time', 'timestamp')]
        if len(discovered) > 1:
            raise ImportProblem('More than one possible time column. Set time_column explicitly.', 'metadata_required', fields=['time_column'])
        time_name = discovered[0] if discovered else None
    if time_name is not None and time_name not in labels:
        raise ImportProblem('The specified time_column is not in the header.', fields=['time_column'])
    wanted = metadata.get('signal_columns', [n for n in labels if n != time_name])
    if not isinstance(wanted, list) or not wanted or len(set(wanted)) != len(wanted) or any(n not in labels or n == time_name for n in wanted):
        raise ImportProblem('signal_columns must select unique numeric signal headers, excluding the time column.')
    indices = [labels.index(n) for n in wanted]
    time_index = labels.index(time_name) if time_name else None
    sample_rows, timestamps = [], []
    for number, row in enumerate(rows[1:], 2):
        if len(row) != len(labels):
            raise ImportProblem(f'Row {number} has {len(row)} fields; expected {len(labels)}. Malformed rows are not dropped.')
        try:
            sample_rows.append([float(row[i]) for i in indices])
            if time_index is not None: timestamps.append(float(row[time_index]))
        except ValueError as exc:
            raise ImportProblem(f'Non-numeric cell on row {number}. Choose signal_columns explicitly when a table also has text event/annotation fields.') from exc
    meta = {**metadata, 'channels': wanted, 'layout': 'samples_first'}
    matrix = np.asarray(sample_rows, dtype=float)
    if time_name is None:
        return mapped_array(matrix, meta, path, reader='stdlib csv + explicit metadata', version='Python 3', extra={'delimiter': delimiter})
    unit = metadata.get('time_unit', TIME_COLUMNS.get(time_name.lower()))
    if unit not in TIME_FACTORS:
        raise ImportProblem('The time column needs a declared unit: s, ms, us or ns. A column named time/timestamp has no assumed unit.', 'metadata_required', fields=['time_unit'])
    times = np.asarray(timestamps, dtype=float) * TIME_FACTORS[unit]
    fs = positive(metadata['fs'], 'fs') if metadata.get('fs') is not None else None
    return timestamped_array(matrix.T, times, meta, path, reader='stdlib csv + explicit timestamps', version='Python 3',
                             nominal_fs=fs, extra={'delimiter': delimiter, 'source_time_unit': unit})


def _numeric(x):
    try: float(x); return True
    except (ValueError, TypeError): return False


def read_json(path, metadata):
    try:
        obj = json.loads(_limited_text(path), parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except (json.JSONDecodeError, ValueError) as exc:
        raise ImportProblem('Invalid JSON or non-standard NaN/Infinity literal.') from exc
    if not isinstance(obj, dict):
        raise ImportProblem('JSON must be a recording object, not an untyped list.')
    if isinstance(obj.get('data'), dict): obj = {**obj, **obj['data']}
    merged = {**obj, **metadata}
    if 'type' in merged and 'modality' not in merged: merged['modality'] = merged['type']
    if 'sfreq' in merged and 'fs' not in merged: merged['fs'] = merged['sfreq']
    matrix = merged.get('values', merged.get('samples'))
    if not isinstance(matrix, list) or not matrix:
        raise ImportProblem('JSON needs a nonempty values or samples matrix.')
    if 'layout' not in merged and 'orientation' not in merged:
        # The documented interchange key `samples` explicitly means sample-major.
        if 'samples' in merged: merged['layout'] = 'samples_first'
        else: raise ImportProblem('JSON values need orientation/layout; matrix axes are not guessed.', 'metadata_required', fields=['layout'])
    try: array = np.asarray(matrix)
    except ValueError as exc: raise ImportProblem('Ragged JSON matrix: every channel/sample row must have equal length.') from exc
    if merged.get('timestamps') is not None:
        unit = merged.get('time_unit', merged.get('timestamp_unit'))
        if unit not in TIME_FACTORS:
            raise ImportProblem('JSON timestamps need an explicit time_unit.', 'metadata_required', fields=['time_unit'])
        layout = merged.get('layout', merged.get('orientation'))
        if layout not in ('samples_first', 'channels_first'):
            raise ImportProblem('Unsupported matrix layout.')
        values = array.T if layout == 'samples_first' else array
        timestamps = np.asarray(merged['timestamps'], dtype=float)*TIME_FACTORS[unit]
        fs = positive(merged['fs'], 'fs') if merged.get('fs') is not None else None
        return timestamped_array(values, timestamps, merged, path, reader='JSON explicit schema', version='1', nominal_fs=fs)
    return mapped_array(array, merged, path, reader='JSON explicit schema', version='1')
