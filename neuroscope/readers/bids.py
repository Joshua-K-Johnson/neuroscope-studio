"""BIDS electrophysiology loader. Dataset metadata is interpreted by MNE-BIDS.

This is not a substitute for the full BIDS validator. Unsupported BIDS modalities
are rejected rather than passed through as anonymous EEG.
"""
from pathlib import Path
import json
import warnings

from ..common import require_choice
from ..errors import ImportProblem, require_module
from .mne_io import serialize_raw, edf_header, validate_companions


def read(root, metadata):
    mne_bids = require_module('mne_bids')
    root = Path(root).resolve()
    descriptors = sorted(root.rglob('dataset_description.json'))
    if not descriptors:
        raise ImportProblem('Select the complete BIDS folder including dataset_description.json.', 'missing_companion')
    opts = [{'id': p.relative_to(root).as_posix(), 'label': p.parent.relative_to(root).as_posix() or '.'}
            for p in descriptors]
    if len(opts) > 1:
        need = require_choice(metadata,'bids_root',opts,'Choose one BIDS dataset root.')
        if need:
            return need
        descriptor = root / metadata['bids_root']
    else:
        descriptor = descriptors[0]
    dataset_root = descriptor.parent
    try:
        about = json.loads(descriptor.read_text(encoding='utf-8-sig'))
    except (ValueError,UnicodeError) as exc:
        raise ImportProblem('Invalid BIDS dataset_description.json.') from exc
    if not about.get('BIDSVersion'):
        raise ImportProblem('BIDSVersion is required in dataset_description.json.', 'metadata_required')
    if about.get('DatasetType','raw') != 'raw':
        raise ImportProblem('BIDS derivative datasets need a typed derivative reader; they are not automatically treated as raw EEG.', 'unsupported_variant')
    candidates = []
    extensions = {'.fif','.edf','.bdf','.vhdr','.set','.sqd','.con','.ds'}
    for path in sorted(dataset_root.rglob('*')):
        if path.suffix.lower() not in extensions or any(p in ('derivatives','sourcedata','code','stimuli') for p in path.relative_to(dataset_root).parts):
            continue
        if any(parent.suffix.lower() in ('.ds','.mff') for parent in path.parents if parent != dataset_root):
            continue
        try:
            bp = mne_bids.get_bids_path_from_fname(path, check=False)
        except Exception:
            continue
        if bp.suffix in ('eeg','ieeg','meg') and bp.split in (None,'01','1'):
            candidates.append((path,bp))
    if not candidates:
        raise ImportProblem('No supported BIDS EEG/iEEG/MEG recording found. MRI/diffusion/fNIRS/behavioral BIDS require their typed readers and sidecar integration; this adapter does not claim those modalities.', 'unsupported_variant')
    choices = [{'id': p.relative_to(root).as_posix(), 'label': p.relative_to(dataset_root).as_posix()}
               for p,bp in candidates]
    if len(choices) > 1:
        need = require_choice(metadata,'entrypoint',choices,'Choose a subject/session/run recording. Other runs are not merged.')
        if need:
            return need
        selected = str(metadata['entrypoint'])
        matches = [(p,bp) for p,bp in candidates if p.relative_to(root).as_posix()==selected]
        if len(matches)!=1:
            raise ImportProblem('BIDS entrypoint is not in the supplied dataset.', 'invalid_selection')
        path,bp = matches[0]
    else:
        path,bp = candidates[0]
    bp.update(root=dataset_root, check=False)
    extra_params = {'preload':False}
    receipts = {'bids_version':str(about['BIDSVersion']),
                'bids_entrypoint':path.relative_to(dataset_root).as_posix(),
                'bids_validation':'MNE-BIDS reader checks only; full BIDS validator not run',
                'sidecar_interpretation':'MNE-BIDS channel types, bad channels, events, sensor geometry and recording metadata'}
    if path.suffix.lower() in ('.edf','.bdf'):
        h = edf_header(path)
        # MNE-BIDS enforces channel sidecar matching. Group filtering would make
        # that mismatch; do not secretly resample to fit the continuous Raw type.
        if len(h['groups'])>1:
            raise ImportProblem('This BIDS EDF/BDF recording has mixed native channel rates. Import the recording with the EDF native-rate-group selector, or provide a deliberately resampled BIDS derivative. No automatic resampling is performed.', 'unsupported_variant')
        extra_params.update(infer_types=True, stim_channel=None)
        receipts['native_sampling_rates'] = h['native_sampling_rates']
    companion_format = {'.vhdr':'brainvision', '.set':'eeglab', '.fif':'fif'}.get(path.suffix.lower())
    if companion_format:
        validate_companions(path,companion_format,root)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            raw = mne_bids.read_raw_bids(bp, extra_params=extra_params,
                                        on_ch_mismatch='raise', verbose='ERROR')
    except Exception as exc:
        raise ImportProblem(f'BIDS recording or sidecar decoding failed: {exc}', 'reader_rejected') from exc
    try:
        if path.suffix.lower() in ('.edf','.bdf'):
            expected = next(iter(h['native_sampling_rates'].values()))
            if abs(raw.info['sfreq']-expected)>1e-9:
                raise ImportProblem('Reader changed the native sampling rate.', 'implicit_resampling')
        notes = [str(w.message) for w in caught]
        notes.append('Full dataset BIDS validation and derivative provenance assessment remain separate checks.')
        out = serialize_raw(raw,path,metadata,root=root,format_id='bids',
            reader_name='mne_bids.read_raw_bids',reader_version=mne_bids.__version__,
            import_notes=notes,receipt_extra=receipts)
        return out
    finally:
        raw.close()
