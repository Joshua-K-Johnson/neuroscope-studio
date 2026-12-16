"""Read NWB objects by their schema class, not by container shape alone."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from ..common import (selection, require_choice, source_receipt, window, mapped_array,
                      timestamped_array, MAX_POINTS, normalized_events)
from ..errors import ImportProblem, require_module
from .containers import guard_hdf5


def read(path, metadata):
    pynwb = require_module('pynwb')
    guard_hdf5(path)
    from pynwb import NWBHDF5IO, TimeSeries
    from pynwb.ecephys import ElectricalSeries
    with NWBHDF5IO(str(path), mode='r', load_namespaces=True) as io:
        nwb = io.read()
        nwb_time = {'kind': 'NWB timestamps_reference_time', 'timestamps_reference_time': nwb.timestamps_reference_time.isoformat(), 'session_start_time': nwb.session_start_time.isoformat()}
        series = {str(obj.object_id): obj for obj in nwb.objects.values() if isinstance(obj, TimeSeries)}
        options = []
        for oid, obj in series.items():
            options.append({'id': oid, 'label': f'{obj.name} · {type(obj).__name__} · {getattr(obj.data, "shape", "external")}',
                            'metadata': {'class': type(obj).__name__, 'unit': str(obj.unit), 'shape': list(getattr(obj.data, 'shape', ()))}})
        tables = {}
        for name, table in nwb.intervals.items():
            key = 'intervals:'+name
            tables[key] = table
            options.append({'id': key, 'label': f'{name} · TimeIntervals · {len(table)} rows', 'metadata': {'class': 'TimeIntervals'}})
        if nwb.units is not None:
            options.append({'id': 'units', 'label': f'Units · {len(nwb.units)} units · spike times', 'metadata': {'class': 'Units'}})
        if not options: raise ImportProblem('NWB contains no supported TimeSeries, TimeIntervals or Units objects.')
        choice = metadata.get('dataset')
        if len(options) > 1 or choice is not None:
            need = require_choice(metadata, 'dataset', options, 'Choose an NWB schema object. Electrical signals, images, intervals and spikes are different data types and are never flattened together.')
            if need: return need
        else: choice = options[0]['id']
        if choice == 'units':
            table = nwb.units
            if 'spike_times' not in table.colnames:
                raise ImportProblem('NWB Units has no spike_times column.', 'unsupported_variant')
            max_units = min(len(table), 200)
            rows, budget = [], 100_000
            for i in range(max_units):
                times = np.asarray(table['spike_times'][i], dtype=float)
                if not np.isfinite(times).all() or (np.diff(times)<0).any():
                    raise ImportProblem('Spike times are nonfinite or out of order.')
                take = min(len(times), budget)
                rows.append({'id': int(table.id[i]), 'spike_times_seconds': times[:take].tolist(), 'source_spikes': len(times), 'returned_spikes': take})
                budget -= take
                if budget <= 0: break
            notes = ['Spike times are relative to NWB timestamps_reference_time. These are point events, not uniformly sampled EEG.']
            return {'kind': 'spikes', 'spikes': {'units': rows, 'meta': source_receipt(path, 'pynwb.NWBHDF5IO', pynwb.__version__, format='NWB Units',
                     source_units=len(table), returned_units=len(rows), is_preview=len(rows)<len(table) or any(r['returned_spikes']<r['source_spikes'] for r in rows),
                     regular_sampling=False, time_origin=nwb_time, warnings=notes)}, 'warnings': notes}
        if choice in tables:
            table = tables[choice]
            events = []
            for i in range(min(len(table), 5000)):
                start, stop = float(table['start_time'][i]), float(table['stop_time'][i])
                if not np.isfinite([start, stop]).all() or stop < start:
                    raise ImportProblem('Invalid NWB interval boundaries.')
                events.append({'time': start, 'duration': stop-start, 'label': f'{table.name}:{table.id[i]}'})
            return {'kind': 'events', 'events': events,
                    'meta': source_receipt(path, 'pynwb.NWBHDF5IO', pynwb.__version__, format='NWB TimeIntervals',
                    regular_sampling=False, source_events=len(table), returned_events=len(events), is_preview=len(events)<len(table),
                    time_origin=nwb_time), 'warnings': []}
        obj = series[str(choice)]
        shape = tuple(getattr(obj.data, 'shape', ()))
        if len(shape) not in (1, 2):
            return {'kind': 'multidimensional', 'array': {'source': Path(path).name, 'schema_class': type(obj).__name__,
                    'shape': list(shape), 'unit': str(obj.unit), 'name': obj.name,
                    'meta': source_receipt(path, 'pynwb.NWBHDF5IO', pynwb.__version__, format='NWB '+type(obj).__name__, value_view_available=False)},
                    'warnings': ['This NWB object is an image/feature/higher-dimensional series; its semantic axes are not represented by the current time-series view. External image/video files are not followed.']}
        n_samples = shape[0]
        n_channels = shape[1] if len(shape) == 2 else 1
        source_unit = str(obj.unit)
        display_unit = {'volts':'V','volt':'V','millivolts':'mV','microvolts':'µV','amperes':'A','seconds':'s'}.get(source_unit.lower(),source_unit)
        base = {**metadata, 'layout': 'samples_first', 'units': display_unit}
        base.setdefault('channels', [f'{obj.name}:{i+1}' for i in range(n_channels)])
        base.setdefault('channel_types', ['misc']*n_channels)
        base.setdefault('modality', 'Electrophysiology' if isinstance(obj, ElectricalSeries) else 'Physiology')
        coords = None
        if isinstance(obj, ElectricalSeries):
            indices = np.asarray(obj.electrodes.data[:], dtype=int)
            if len(indices) != n_channels:
                raise ImportProblem('NWB electrode-region length disagrees with signal channel count.')
            electrode_table = obj.electrodes.table
            ids = [int(electrode_table.id[i]) for i in indices]
            base.setdefault('channels', [f'electrode_{i}' for i in ids])
            # Preserve electrode identities even if the user gives friendly labels.
            if 'channels' not in metadata: base['channels'] = [f'electrode_{i}' for i in ids]
            coords = []
            if all(k in electrode_table.colnames for k in ('x', 'y', 'z')):
                for name, i in zip(base['channels'], indices):
                    xyz = [float(electrode_table[k][i]) for k in ('x', 'y', 'z')]
                    if np.isfinite(xyz).all():
                        coords.append({'name': name, 'xyz': xyz, 'unit': 'm', 'frame': 'NWB electrode table reference'})
        rate = float(obj.rate) if obj.rate is not None else None
        if obj.timestamps is None:
            if rate is None or rate <= 0:
                raise ImportProblem('NWB TimeSeries has neither explicit timestamps nor a valid rate.')
            start, stop, win = window(n_samples, rate, metadata, n_channels)
            times = float(obj.starting_time or 0) + np.arange(start, stop)/rate
        else:
            if len(obj.timestamps) != n_samples:
                raise ImportProblem('NWB timestamp count does not match data samples.')
            if n_samples > 5_000_000:
                raise ImportProblem('The explicit NWB timestamp array exceeds this preview implementation. Export a bounded time window with NWB tooling.', 'preview_limit')
            all_times = np.asarray(obj.timestamps[:], dtype=float)
            from ..common import interval_metadata, positive
            interval_metadata(all_times)
            t0 = float(all_times[0])
            start_s = float(metadata.get('start', 0))
            seconds = positive(metadata.get('seconds', 20), 'seconds')
            start = int(np.searchsorted(all_times, t0+start_s))
            stop = min(int(np.searchsorted(all_times, t0+start_s+seconds)), start+max(1, MAX_POINTS//n_channels))
            if start>=n_samples or stop<=start: raise ImportProblem('No NWB samples in the selected window.')
            times = all_times[start:stop]
            win = {'sample_start': start, 'sample_stop': stop, 'source_samples': n_samples,
                   'is_preview': start>0 or stop<n_samples, 'sample_rate_changed': False}
        values = np.asarray(obj.data[start:stop])
        if values.dtype.kind not in 'biuf':
            raise ImportProblem('NWB TimeSeries contains text, object or complex values; these are not converted into physiological samples.', 'unsupported_variant')
        values = values.astype(float)
        if values.ndim == 1: values = values[:, None]
        conversion, offset = float(obj.conversion), float(obj.offset)
        factors = np.ones(n_channels)
        if isinstance(obj, ElectricalSeries) and obj.channel_conversion is not None:
            factors = np.asarray(obj.channel_conversion[:], dtype=float)
            if factors.shape != (n_channels,): raise ImportProblem('NWB channel conversion length mismatch.')
        if not np.isfinite([conversion, offset]).all() or not np.isfinite(factors).all():
            raise ImportProblem('NWB conversion, offset or channel factors are nonfinite.')
        values = values * conversion * factors[None, :] + offset
        # timestamped_array is handed just this bounded preview; restore source bounds below.
        result = timestamped_array(values.T, times, {**base, 'start': 0, 'seconds': max(1, float(times[-1]-times[0])+1)}, path,
                    reader='pynwb.NWBHDF5IO', version=pynwb.__version__, nominal_fs=rate,
                    extra={'nwb_object_id': str(choice), 'nwb_class': type(obj).__name__, 'nwb_name': obj.name,
                           'original_unit': source_unit,
                           'scaling': {'conversion': conversion, 'offset': offset, 'channel_conversion': factors.tolist()},
                           'coordinates': coords or None, 'coordinate_frame': 'NWB electrode table reference' if coords else None,
                           'channel_types_verified': 'channel_types' in metadata})
        result['data']['meta']['window'] = win
        result['data']['meta']['time_origin'] = {**nwb_time, 'preview_origin_seconds': float(times[0])}
        if win['is_preview']: result['warnings'].append('Returned data are the disclosed NWB sample window; the file remains unchanged.')
        return result
