"""Machine-readable coverage: implemented adapters and explicit gaps, never universal claims."""
from __future__ import annotations
import importlib.util
from importlib.metadata import version, PackageNotFoundError

MNE_SOURCE = 'https://mne.tools/stable/api/reading_raw_data.html'
NIB_SOURCE = 'https://nipy.org/nibabel/manual.html'


def capability(id, label, extensions, kind, packages, reader, limitations, *, implemented=True, source=None, validation='adapter; fixture coverage varies'):
    return dict(id=id, label=label, extensions=extensions, kind=kind, packages=packages,
                reader=reader, implemented=implemented, limitations=limitations, source=source,
                validation=validation)


CAPABILITIES = [
    capability('table', 'CSV / TSV / delimited tables', ['.csv', '.tsv', '.txt'], 'timeseries', ['numpy'], 'stdlib csv + explicit metadata', 'Explicit units, modality and either fs or time units. Ragged, nonnumeric and missing rows rejected.', validation='calibrated and negative fixtures'),
    capability('json', 'NeuroScope JSON interchange', ['.json'], 'timeseries', ['numpy'], 'explicit JSON schema', 'Axes, units and sampling metadata required; no pickle or code.', validation='schema and timing fixtures'),
    capability('edf', 'EDF / continuous EDF+', ['.edf'], 'timeseries', ['mne'], 'mne.io.read_raw_edf', 'Select native-rate group for mixed rates. Discontinuous EDF+D rejected. Annotation timing retained.', source=MNE_SOURCE, validation='calibration, rate-group and discontinuity fixtures'),
    capability('bdf', 'BDF / continuous BDF+', ['.bdf'], 'timeseries', ['mne'], 'mne.io.read_raw_bdf', 'Signed 24-bit calibration handled by MNE; native-rate selection. BDF+D rejected.', source=MNE_SOURCE, validation='signed calibration fixture'),
    capability('brainvision', 'BrainVision', ['.vhdr', '.ahdr', '.eeg', '.vmrk'], 'timeseries', ['mne'], 'mne.io.read_raw_brainvision', 'Header + data + marker companions required; entrypoint .vhdr. External paths blocked.', source=MNE_SOURCE, validation='units and marker fixture'),
    capability('fif', 'FIF raw / epochs / evoked', ['.fif', '.fif.gz'], 'timeseries/epochs/evoked', ['mne'], 'MNE FIF readers', 'Required split files preserved. No filters, projections, reference or whitening applied by import.', source=MNE_SOURCE, validation='mixed-unit raw, epochs and evoked-condition fixtures'),
    capability('eeglab', 'EEGLAB continuous / epochs', ['.set', '.fdt'], 'timeseries/epochs', ['mne'], 'MNE EEGLAB readers', 'Provide .set and referenced .fdt. Use variant=epochs for epoched .set; geometry is reader-provided.', source=MNE_SOURCE),
    capability('gdf', 'GDF', ['.gdf'], 'timeseries', ['mne'], 'mne.io.read_raw_gdf', 'Adapter present, but raw native-rate preservation is not independently verified for every GDF version.', source=MNE_SOURCE, implemented=False, validation='blocked pending native-rate audit'),
    capability('neuroscan', 'Neuroscan CNT', ['.cnt'], 'timeseries', ['mne'], 'mne.io.read_raw_cnt', 'Must select Neuroscan versus ANT; .cnt is ambiguous.', source=MNE_SOURCE),
    capability('ant', 'ANT Neuro CNT', ['.cnt'], 'timeseries', ['mne', 'antio'], 'mne.io.read_raw_ant', 'Explicit vendor choice; antio extra required.', source=MNE_SOURCE),
    capability('egi', 'EGI binary / MFF', ['.raw', '.mff'], 'timeseries', ['mne'], 'mne.io.read_raw_egi', 'MFF is a directory bundle; generic .raw needs format=egi.', source=MNE_SOURCE),
    capability('ctf', 'CTF MEG', ['.ds'], 'timeseries', ['mne'], 'mne.io.read_raw_ctf', 'Supply complete directory, no default system-clock truncation. Vendor fixture validation pending.', source=MNE_SOURCE),
    capability('kit', 'KIT / Ricoh MEG', ['.sqd', '.con'], 'timeseries', ['mne'], 'mne.io.read_raw_kit', 'Acquisition metadata retained; missing head digitization remains unknown.', source=MNE_SOURCE),
    capability('bti', 'BTI / 4D MEG', ['c,rfDC', 'config', 'hs_file'], 'timeseries', ['mne'], 'mne.io.read_raw_bti', 'Explicit format=bti and entrypoint; config companion mandatory.', source=MNE_SOURCE),
    capability('curry', 'Curry', ['.cdt', '.dat'], 'timeseries', ['mne'], 'mne.io.read_raw_curry', 'Curry companion files required. Ambiguous .dat needs explicit format.', source=MNE_SOURCE),
    capability('persyst', 'Persyst', ['.lay', '.dat'], 'timeseries', ['mne'], 'mne.io.read_raw_persyst', 'Select .lay header with its data companion.', source=MNE_SOURCE),
    capability('nihon', 'Nihon Kohden', ['.eeg', '.pnt', '.log'], 'timeseries', ['mne'], 'mne.io.read_raw_nihon', 'Ambiguous .eeg needs explicit format=nihon and companions.', source=MNE_SOURCE),
    capability('nicolet', 'Nicolet', ['.data', '.head'], 'timeseries', ['mne'], 'mne.io.read_raw_nicolet', 'Explicit eeg/seeg/ecog channel_type; mandatory header.', source=MNE_SOURCE),
    capability('nedf', 'Neuroelectrics NEDF', ['.nedf'], 'timeseries', ['mne'], 'mne.io.read_raw_nedf', 'Variants limited to the installed MNE reader.', source=MNE_SOURCE),
    capability('nsx', 'Blackrock NSx continuous', ['.ns1', '.ns2', '.ns3', '.ns4', '.ns5', '.ns6'], 'timeseries', ['mne'], 'mne.io.read_raw_nsx', 'Continuous signals only; NSx packet gaps need independent validation before production.', source=MNE_SOURCE, implemented=False, validation='blocked pending packet-gap audit'),
    capability('bci2000', 'BCI2000 recordings', ['.dat'], 'timeseries', ['mne'], 'mne.io.read_raw_bci2k', 'Known BCI2000 header or explicit format required; states retained by MNE.', source=MNE_SOURCE),
    capability('snirf', 'SNIRF fNIRS', ['.snirf'], 'timeseries', ['mne','h5py'], 'mne.io.read_raw_snirf', 'One CW/supported processed measurement block. TD/FD/DCS, multiple blocks and irregular time rejected.', source='https://github.com/fNIRS/snirf', validation='continuous-wave calibrated fixture'),
    capability('nirx', 'NIRx fNIRS', ['.hdr', '.wl1', '.wl2'], 'timeseries', ['mne'], 'mne.io.read_raw_nirx', 'Provide full NIRx bundle; .hdr recognized only with optical companions.', source=MNE_SOURCE),
    capability('eyelink', 'EyeLink ASCII', ['.asc'], 'timeseries', ['mne'], 'mne.io.read_raw_eyelink', 'ASCII exports, not proprietary EyeLink EDF; clock gaps require native audit.', source=MNE_SOURCE, implemented=False, validation='blocked pending gap and unit audit'),
    capability('nifti', 'NIfTI-1 / NIfTI-2 and paired images', ['.nii', '.nii.gz', '.hdr', '.img'], 'volume', ['nibabel'], 'NiBabel scaling + affine-aware canonical axes', 'Scalar 3D/4D only; explicitly bounded volume preview, no guessed fMRI. Obliquity and unknown coordinates retained.', source=NIB_SOURCE, validation='signed scaling, affine and 4D fixtures'),
    capability('other_volume', 'MGH / MGZ / AFNI / MINC / Analyze', ['.mgh', '.mgz', '.head', '.brik', '.mnc'], 'volume', ['nibabel'], 'nibabel.load', 'Complete companion bundles and installed codec support required. Affine provenance varies by format.', source=NIB_SOURCE),
    capability('cifti', 'CIFTI-2', ['.dtseries.nii', '.dscalar.nii', '.dlabel.nii', '.dconn.nii', '.ptseries.nii', '.pscalar.nii', '.pconn.nii'], 'grayordinates', ['nibabel'], 'NiBabel CIFTI axes', 'Typed axes and bounded values, not a conventional voxel view.', source=NIB_SOURCE, validation='series/brain-model axis fixture'),
    capability('gifti', 'GIFTI', ['.gii', '.gii.gz'], 'surface', ['nibabel'], 'NiBabel GIFTI intents', 'Mesh/metric/label metadata and values; external binary references rejected.', source=NIB_SOURCE, validation='pointset/triangle fixture'),
    capability('tractogram', 'TRK / TCK streamlines', ['.trk', '.tck'], 'tractogram', ['nibabel'], 'nibabel.streamlines', 'Bounded streamline preview in RAS+ mm; no connectivity inference.', source=NIB_SOURCE),
    capability('dicom', 'Classic single-frame DICOM MR/CT series', ['.dcm', '.dicom', 'DICM signature'], 'volume', ['pydicom','nibabel'], 'pydicom + geometry validation', 'One scalar series with uniform geometry. Enhanced/mosaic/multi-timepoint variants require dcm2niix. Missing end slices cannot be inferred.', source='https://pydicom.github.io/pydicom/stable/', validation='signed pixel scaling, geometry, multislice fixtures'),
    capability('bids', 'BIDS datasets and sidecars', ['dataset_description.json','events.tsv','channels.tsv','electrodes.tsv','coordsystem.json'], 'dataset', ['mne_bids'], 'mne-bids + underlying readers', 'Dataset organization, not binary format. Full dataset schema validation is a separate BIDS-validator gate.', source='https://bids-specification.readthedocs.io/en/stable/'),
    capability('xdf', 'XDF multi-stream recordings', ['.xdf', '.xdfz'], 'timeseries/events', ['pyxdf'], 'pyxdf', 'Explicit stream choice; original timestamps by default, optional disclosed clock correction, never automatic dejittering.', source='https://github.com/xdf-modules/pyxdf'),
    capability('nwb', 'NWB 2.x', ['.nwb'], 'timeseries/spikes/events/multidimensional', ['pynwb','h5py'], 'PyNWB schema objects', 'Select schema object. Electrical conversion/offset applied. External HDF5 links rejected.', source='https://pynwb.readthedocs.io/', validation='ElectricalSeries conversion and Units fixtures'),
    capability('mat', 'MAT v4-v7.3 explicitly mapped numeric array', ['.mat'], 'timeseries', ['scipy','h5py'], 'scipy.io / h5py', 'Variable, axes, units, sample rate and modality required. Structured/cell arrays need domain-specific adapters.', source='https://docs.scipy.org/doc/scipy/reference/generated/scipy.io.loadmat.html', validation='mapping and missing-metadata fixtures'),
    capability('hdf5', 'Generic HDF5 explicitly mapped dataset', ['.h5','.hdf5'], 'timeseries', ['h5py'], 'h5py', 'Dataset selection and metadata required. External/virtual data storage blocked.', source='https://docs.h5py.org/en/stable/', validation='mapping and external-link fixtures'),
    capability('numpy', 'Numeric NumPy arrays', ['.npy','.npz'], 'timeseries', ['numpy'], 'numpy.load allow_pickle=False', 'Explicit axes/units/fs; object/pickled arrays rejected, including pickled research dictionaries.', source='https://numpy.org/doc/stable/reference/generated/numpy.load.html', validation='safe numeric and pickle rejection fixtures'),
    capability('mef', 'MEF2 / MEF3', ['.mef','.mefd'], 'timeseries', ['pymef'], 'specialized encrypted/discontinuous adapter', 'Declared coverage gap; encryption, per-channel sampling and discontinuities require dedicated validation.', implemented=False, source='https://github.com/msel-source/meflib'),
    capability('spike_vendor', 'Neuralynx / Plexon / Open Ephys / SpikeGLX / Intan', ['.ncs','.nev','.plx','.pl2','.rhd','.rhs','.continuous','.ap.bin'], 'timeseries/spikes', ['neo'], 'vendor/Neo/SpikeInterface adapter', 'Declared coverage gap; raw binary cannot be decoded without companion schema, scales and clock definitions.', implemented=False, source='https://neo.readthedocs.io/'),
    capability('fnirs_advanced', 'Time-domain / frequency-domain / DCS optical data', ['.snirf','vendor-specific'], 'optical', [], 'specialized optical adapter', 'Not supported by the current continuous-wave SNIRF adapter.', implemented=False, source='https://github.com/fNIRS/snirf'),
    capability('live', 'LSL / BrainFlow / JSON WebSocket / serial', ['live'], 'live', ['websockets'], 'optional local bridge.py', 'Device-specific setup, timestamps and units required; see bridge CLI. Device hardware not tested.', source='https://labstreaminglayer.readthedocs.io/'),
    capability('realtime_imaging', 'Real-time fMRI / MEG scanner pipelines', ['DICOM series','FieldTrip buffer','RDA','RT protocols'], 'live', [], 'acquisition-specific bridge', 'Declared integration gap. Scanner and vendor SDK streams require validated acquisition adapters.', implemented=False, source='https://opennft.org/'),
]


def capabilities():
    out = []
    for item in CAPABILITIES:
        entry = dict(item)
        deps = {}
        for name in entry['packages']:
            installed = importlib.util.find_spec(name) is not None
            try: ver = version(name.replace('_','-')) if installed else None
            except PackageNotFoundError: ver = 'installed'
            deps[name] = {'installed': installed, 'version': ver}
        entry['dependencies'] = deps
        entry['available'] = entry['implemented'] and all(x['installed'] for x in deps.values())
        entry['supported'] = entry['available']
        entry['validation_scope'] = 'software fixture tests only; not clinical/device/scientific validation'
        out.append(entry)
    return {'schema_version': 'neuroscope.capabilities/1', 'universal_support': False,
            'capabilities': out, 'scope': 'Declared format families with bounded previews and explicit unsupported variants.'}
