from __future__ import annotations

from pathlib import Path
import re
import numpy as np

from ..errors import ImportProblem, require_module
from ..common import source_receipt, selection, require_choice, MAX_POINTS, check_array, uniform_units, modality_for
from .mne_io import _channel_info, validate_companions


def read(path, format_id, metadata, root):
    mne = require_module('mne')
    validate_companions(path, format_id, root)
    variant = metadata.get('variant') or ('evoked' if re.search(r'[-_]ave\.fif(?:\.gz)?$', Path(path).name, re.I) else 'epochs')
    if variant == 'evoked':
        if format_id != 'fif': raise ImportProblem('The evoked-response adapter currently reads FIF only.', 'unsupported_variant')
        try: all_evoked = mne.read_evokeds(str(path), baseline=None, proj=False, verbose='ERROR')
        except Exception as exc: raise ImportProblem(f'MNE evoked decoding failed: {exc}', 'reader_rejected') from exc
        options = [{'id': str(i), 'label': f'{e.comment} · {e.nave} averages · {e.data.shape}', 'metadata': {'nave':int(e.nave)}} for i,e in enumerate(all_evoked)]
        if len(options)>1 or metadata.get('condition') is not None:
            need = require_choice(metadata, 'condition', options, 'Choose an evoked condition. Conditions are not concatenated into a continuous signal.')
            if need: return need
            obj = all_evoked[int(metadata['condition'])]
        else: obj = all_evoked[0]
        if obj.data.size > MAX_POINTS: raise ImportProblem('Evoked object exceeds the bounded preview limit; select channels in a documented MNE derivative.', 'preview_limit')
        values = check_array(obj.data)
        types, units, coords, frame, verified = _channel_info(obj, metadata)
        notes = ['These are precomputed averaged responses, not continuous raw samples. Existing averaging/preprocessing history may be external to this file.']
        return {'kind':'evoked', 'evoked': {'source':Path(path).name,'fs':float(obj.info['sfreq']),
                'channels':list(obj.ch_names),'channel_types':types,'channel_units':units,'units':uniform_units(units),
                'times':obj.times.tolist(),'values':values.tolist(),'nave':int(obj.nave),'comment':obj.comment,
                'meta':source_receipt(path,'mne.read_evokeds',mne.__version__,format='FIF evoked',
                      coordinates=coords,coordinate_frame=frame,baseline_from_file=list(obj.baseline) if obj.baseline else None,warnings=notes)},'warnings':notes}
    if variant != 'epochs': raise ImportProblem('Unknown structured recording variant.')
    try:
        if format_id == 'fif':
            obj = mne.read_epochs(str(path),preload=False,proj=False,verbose='ERROR')
        elif format_id == 'eeglab':
            obj = mne.read_epochs_eeglab(str(path),verbose='ERROR')
        else: raise ImportProblem('Epoched-data import currently supports FIF and EEGLAB.', 'unsupported_variant')
    except ImportProblem: raise
    except Exception as exc: raise ImportProblem(f'MNE epoch decoding failed: {exc}', 'reader_rejected') from exc
    try:
        types,units,coords,frame,verified = _channel_info(obj,metadata)
        nt = len(obj.times)
        nch = len(obj.ch_names)
        total = len(obj.events)
        start = int(metadata.get('epoch_start',0))
        wanted = int(metadata.get('epochs',10))
        if start<0 or start>=total or wanted<1: raise ImportProblem('Invalid epoch_start/epochs selection.')
        if nch*nt>MAX_POINTS: raise ImportProblem('A single epoch exceeds the preview limit.', 'preview_limit')
        stop = min(total,start+wanted,start+max(1,MAX_POINTS//(nch*nt)))
        selected = obj[start:stop]
        values = selected.get_data(copy=True)
        if not np.isfinite(values).all(): raise ImportProblem('Nonfinite epoch values.')
        notes = ['Epoch structure, time zero, event codes and channel axes are preserved. Epochs are not flattened into continuous time.']
        if stop<total or start>0: notes.append('Only the explicitly bounded epoch range is returned.')
        return {'kind':'epochs','epochs': {'source':Path(path).name,'fs':float(obj.info['sfreq']),
                'channels':list(obj.ch_names),'channel_types':types,'channel_units':units,'units':uniform_units(units),
                'times':obj.times.tolist(),'values':values.tolist(),'orientation':'epochs_channels_samples',
                'event_id':{str(k):int(v) for k,v in obj.event_id.items()},'events':selected.events.tolist(),
                'meta':source_receipt(path,'MNE epochs reader',mne.__version__,format=format_id+' epochs',
                      coordinates=coords,coordinate_frame=frame,baseline_from_file=list(obj.baseline) if obj.baseline else None,
                      window={'epoch_start':start,'epoch_stop':stop,'source_epochs':total,'is_preview':start>0 or stop<total},warnings=notes)},'warnings':notes}
    finally:
        close = getattr(obj,'close',None)
        if close: close()
