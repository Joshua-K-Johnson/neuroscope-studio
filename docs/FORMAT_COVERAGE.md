# Input coverage: scientific data, metadata, and live sources

Reviewed against primary documentation on **2026-12-16**.

## Purpose and limits

NeuroScope's target is a common workspace for neurophysiology and neuroimaging. This document is the **coverage plan**, not a declaration that every listed format is implemented or scientifically validated. Proprietary revisions, incomplete metadata, unsupported compression, and undocumented laboratory exports make a truthful claim of “all files correctly interpreted” impossible without specifying the file variant and checking the result.

For the running build, use the capability registry in `neuroscope/`, the installed reader versions, and the recorded results in `tests/`. A format named in this document is not automatically a working import path. A passing synthetic fixture is evidence for that fixture; it does not validate all recordings from that manufacturer.

The [scientific import contract](SCIENTIFIC_IMPORT_CONTRACT.md) defines how an importer must expose uncertainty, preserve meaning, and restrict analyses when metadata are missing.

## Four independent dimensions of an input

The application must identify these separately:

1. **Measurement:** EEG, ECoG, MEG, optical intensity, BOLD MRI, gaze position, skin conductance, or another measurement.
2. **Representation:** continuous samples, irregular samples, epochs, averages, events, spike trains, a volume, a surface, a graph, or a derived statistic.
3. **Storage:** EDF, BrainVision, NIfTI, NWB, a schema inside HDF5, a table, or another encoding.
4. **Transport:** local files, a directory/bundle, an archive, a local hardware bridge, or an authorized remote stream.

A `.nii` suffix does not establish that data are fMRI. An HDF5 container does not identify a signal. A WebSocket connection does not establish sampling frequency, calibration, or clock synchronization. The import contract is therefore attached to the decoded object and its provenance, not just to an extension.

## Support labels

| Label | Required evidence | What it does not mean |
| --- | --- | --- |
| **Implemented** | A callable reader path exists for a specified format/variant. | Its numerical interpretation has been verified on all variants. |
| **Tested** | Identified fixtures, checks and reader versions have a reproducible passing result. | Clinical validation or universal manufacturer compatibility. |
| **Optional adapter** | Implemented path depends on explicitly named local packages or tools; availability is checked at runtime. | The dependency is installed merely because its name appears in documentation. |
| **Adapter candidate** | A primary-source reader or conversion route has been identified; integration still needs implementation and evidence. | The current application accepts the format. |
| **Planned** | The scientific object or device family is in scope, but no completed ingestion path is being asserted. | A file can be safely forced through a generic parser. |
| **Unsupported variant** | A reader detects a variant it cannot preserve correctly and returns an actionable error. | Corrupt data should be replaced with zeros or guessed metadata. |

“Tested” should be recorded per format variant and operation, not as a single project-wide badge. For example, inspecting metadata, rendering a bounded preview, exporting a derivative and preserving every acquisition field are separate capabilities.

## File and directory taxonomy

All routes in the following tables are **coverage targets or adapter candidates** unless the executable registry and test evidence establish their current status. Candidate libraries are not a claim that NeuroScope has integrated every feature of those libraries.

### Electrophysiology and events

| Measurement family | Formats/bundles to account for | Candidate reader route | Essential distinctions |
| --- | --- | --- | --- |
| Scalp EEG, sleep EEG, ERP and BCI recordings | EDF/EDF+, BDF/BDF+, BrainVision `.vhdr/.eeg/.vmrk`, EEGLAB `.set` with optional `.fdt`, FIF | MNE; format-specific browser readers only for declared variants | Continuous versus interrupted recording, native channel rates, physical calibration, event/annotation channels, reference and sensor geometry. [S1–S3] |
| Other research/clinical EEG systems | ANT/Neuroscan CNT, GDF, EGI simple binary/MFF, Curry, Nicolet, Nihon Kohden, Persyst, eXimia, NEDF, BCI2000 | The specific MNE reader, with required companion files and version constraints | `.cnt`, `.eeg`, `.dat` and `.bin` are ambiguous. Select by verified format structure, not suffix alone. [S1, S2] |
| Intracranial EEG, ECoG, SEEG, DBS and LFP | EDF, BrainVision, FIF, MEF, NSx, Neuralynx, NWB and supported vendor formats | MNE, PyNWB or Neo according to the actual representation | Electrode contacts, shafts/grids, reference pairs, implant coordinates and tissue location are not scalp montage positions. [S1, S4, S5] |
| SQUID MEG and OPM MEG | Neuromag/MEGIN FIF, CTF `.ds` directories, KIT/Yokogawa files, BTI/4D directories, FIL OPM and Artemis123 files | MNE manufacturer-specific readers | Magnetometer versus gradiometer units, sensor orientations, reference/compensation channels, head-position data and coordinate transformations. [S6] |
| Extracellular probes and spike data | NWB, Intan, Open Ephys, SpikeGLX/Neuropixels, Blackrock, Plexon, Neuralynx, Spike2/CED, TDT, SpikeGadgets and supported related formats | Neo/PyNWB; a separate spike-analysis integration where appropriate | Analog samples, threshold events, spike times, sorted unit IDs and waveform snippets are different objects. Preserve block/segment boundaries. [S4, S5] |
| Intracellular and patch-clamp recordings | Axon/ABF and other explicitly supported intracellular formats | Neo/PyNWB or the relevant acquisition reader | Voltage versus current, clamp mode, stimulus waveform, sweep boundaries and acquisition gains. [S4] |
| Event markers, annotations and behavioral responses | BIDS `events.tsv` plus optional JSON, BrainVision markers, EDF TAL annotations, FIF events, device trigger channels, XDF marker streams | Format-specific parser or BIDS-aware loader | Condition/type, duration, sample index, time origin and event-source clock must survive import. Text event streams must not be coerced into numeric channels. [S3, S7, S8] |

### Images, spatial objects and optical measurements

| Measurement/object family | Formats/bundles to account for | Candidate reader route | Essential distinctions |
| --- | --- | --- | --- |
| Structural MRI and BOLD/other MR image series | NIfTI-1/2 `.nii/.nii.gz`, supported paired image/header files, Analyze, AFNI BRIK/HEAD, MINC, MGH/MGZ, Philips PAR/REC | NiBabel | Data scaling, signed values, affine/qform/sform, voxel spacing, spatial/time units, intent and dimensional meaning. A fourth dimension alone does not identify time or BOLD. [S9–S11] |
| Scanner DICOM series | Single-frame series, supported enhanced multiframe and vendor-specific MR encodings | dcm2niix conversion plus retained conversion receipt and sidecars; a dedicated DICOM pathway when necessary | Group series and frames correctly; do not sort by filename and assume slice order. Compression and vendor sequence variants require explicit support. [S12] |
| Diffusion MRI and related derivatives | NIfTI plus `.bval/.bvec` and JSON; tensors, scalar maps and tractograms as separate objects | NiBabel plus a dedicated diffusion/tractography adapter | Number of gradients must match volumes; preserve the gradient coordinate convention and image transform. Tractography is not a dense image time series. [S13] |
| Surface and grayordinate data | GIFTI, CIFTI-2, FreeSurfer surfaces/annotations/morphometry | NiBabel and surface-aware visualization | Vertex topology, hemisphere, surface-space coordinates, brain-model axes and parcel labels. CIFTI files ending in `.nii` must not be routed into an ordinary voxel-volume viewer. [S9] |
| Source estimates, transforms, atlases and statistical outputs | Source time courses, dipoles, source meshes, transformation matrices, statistical images, ROI labels, covariance/connectivity matrices | Object-specific readers; separate derivative registry | Preserve the meaning and units of values, coordinate space, node/vertex order, statistical contrast and preprocessing history. These are not raw sensor potentials. |
| fNIRS and related optical hemodynamics | SNIRF, NIRx folders, Hitachi, BOXY, and recognized legacy NIRS schemas | MNE for supported variants; schema-aware SNIRF and conversion tools | Wavelengths, source–detector pairs, optode coordinates, short channels and intensity/optical-density/hemoglobin distinctions. [S14–S16] |
| Extended anatomical/functional context | CT, PET, MR spectroscopy, optical/calcium-imaging movies and other related modalities | **Planned separate modality adapters**, not the EEG or BOLD default reader | Retain native acquisition/measurement semantics. Inclusion in future scope does not imply implemented diagnostic interpretation or image reconstruction. |

**SNIRF is broader than a continuous-wave reader.** Its specification includes frequency-domain, time-domain, diffuse-correlation and processed measurements. MNE's documented `read_raw_snirf` describes a continuous-wave reader. Support for one subset must not be advertised as all SNIRF. [S14, S15]

### Peripheral physiology, behavior and generic scientific storage

| Input family | Examples | Required import behavior |
| --- | --- | --- |
| ECG/EOG/EMG and physiological channels | EDF or other supported instrument files; calibrated tables | Keep channel-specific type, units, native rate and acquisition filters. Re-referencing an entire mixed EEG/ECG/trigger matrix is not an acceptable default. [S17] |
| Autonomic and cardiorespiratory measurements | EDA/GSR, PPG, pulse/SpO2, respiration, temperature | Distinguish physical measurement from a derived device score; preserve sensor units, validity flags and start offset. BIDS physiology provides a table-plus-metadata route. [S18] |
| Motion and interaction | Accelerometers, gyroscopes, head motion, force, button presses, touch and task logs | Keep axes, spatial frame, calibration and source clock. Continuous movement and discrete responses require different representations. |
| Eye tracking and pupillometry | EyeLink ASCII, known vendor exports, BIDS physiology | Preserve left/right eye, gaze coordinate system, pupil units, blinks, saccades, validity/missingness and event timing. [S19, S18] |
| CSV, TSV and JSON tables | Samples, events, metadata or statistics | Require or explicitly inspect header/schema, axis orientation, time units, sampling rate, channel types and measurement units. Malformed rows must not be silently dropped. |
| Numeric NPY/NPZ arrays | Continuous samples, epochs, model outputs | Require array selection and explicit dimension mapping. Preserve numeric dtype and reject object/pickled arrays in ordinary untrusted import. [S20] |
| MATLAB MAT, HDF5 and Zarr containers | Domain schemas or arbitrary laboratory arrays | First discover datasets/groups and metadata. Use a named domain reader or an explicit mapping. A container reader alone does not supply scientific meaning. |
| NWB | Multiple acquisition/processing series, electrode tables, events and units | Offer object/series selection and preserve links to electrodes and timestamps. Do not choose the first numeric dataset as EEG. [S5] |
| XDF | Multiple synchronized numeric and marker streams | Inspect all streams; select or combine them deliberately while preserving their clocks, rates and recording gaps. MNE recommends pyxdf rather than a universal automatic XDF interpretation. [S2, S8] |
| BIDS dataset folders | Raw files, inherited JSON metadata, channels, electrodes, coordinates, events, participants and sessions | Resolve companions and metadata inheritance together. A file may be decoded without being sufficient for the intended BIDS-aware analysis. [S7, S13, S18, S21] |
| ZIP/archive and directory uploads | BrainVision triplets, CTF/MFF/NIRx datasets, complete BIDS bundles | Preserve relative paths and companion associations. Archives are transport containers; safely unpacking one is not scientific decoding. Reject path traversal, conflicting bundle paths and excessive expansion. |

## Live and replay inputs

| Transport/acquisition | Target pathway | What must be retained or checked |
| --- | --- | --- |
| LSL numeric streams | Local LSL inlet to timestamp-preserving bridge | Source ID, channel metadata, per-sample timestamps, nominal/effective rate, clock corrections, gaps and discontinuities. [S8, S22] |
| LSL markers and irregular streams | Dedicated event/irregular-data stream | Do not replace zero/irregular nominal rate with 250 Hz. Text event values stay text; numeric data stay associated with their actual timestamps. [S8, S22] |
| BrainFlow devices | Local device adapter using the declared board and preset | Device/firmware, channel identities, native rates, units, auxiliary channels and timestamp behavior. [S23] |
| FieldTrip buffer | Protocol-aware local client/bridge | Header, sample matrix and events; extended calibration metadata where required. [S24] |
| Vendor SDK, TCP/UDP, USB, serial or Bluetooth/BLE | Explicit device/protocol adapter | Transport bytes are not automatically samples. Parse framing, packet sequence, calibration, rate, dropped packets and channel layout for that device. |
| WebSocket | Typed NeuroScope bridge messages | Establish metadata before sample ingestion; retain sample timestamps, sequence numbers, message schema and disconnection/restart boundaries. It is a delivery mechanism, not a scientific file format. |
| Real-time MRI | Scanner-side completed-file/volume watcher, with conversion and image metadata | Volume/series identity, acquisition/TR timing, complete writes, orientation and reconstruction provenance. [S25] |
| File replay / synthetic demo | Explicit replay or generator mode | Distinguish acquisition time, replay time and wall-clock arrival. Synthetic streams remain labeled synthetic in charts and exports. BrainFlow replay can use original or regenerated timestamps. [S23] |

LSL timestamps are not automatically Unix time. Its documented synchronization uses clock offsets and preserves the information needed for alignment. A browser receive timestamp measures arrival, not acquisition; cross-modal inference must not assume the two are equivalent. [S8]

## Coverage priorities

This is a proposed sequence, not an implementation-status claim:

1. **Reliable core:** explicit tables/arrays, EDF/BDF variants, BrainVision bundles, FIF/EEGLAB through established readers, NIfTI with geometry, event metadata and import receipts.
2. **Broader laboratory interoperability:** BIDS bundles, XDF stream selection, SNIRF subset handling, NWB series selection, MEG/clinical-reader integration, large-file windowing.
3. **Acquisition:** timestamp-preserving LSL/BrainFlow and device adapters, replay tests, discontinuity and reconnect behavior.
4. **Specialized representations:** diffusion/tractograms, grayordinates/surfaces, spike data, intracranial geometry, source derivatives and other modalities.

The architecture should not force every family into a rectangular EEG matrix. At minimum it needs typed regular/irregular time series, events, epochs, images, surfaces/grayordinates, spike trains and derived results.

## Primary sources

The sources below support format capabilities and interpretation constraints. They do not verify NeuroScope's implementation. Library documentation can change; each import receipt must record the versions actually used.

- **S1 — MNE raw-reader API:** https://mne.tools/stable/api/reading_raw_data.html
- **S2 — MNE EEG import guide:** https://mne.tools/stable/auto_tutorials/io/20_reading_eeg_data.html
- **S3 — EDF+ specification:** https://edfplus.info/specs/edfplus.html
- **S4 — Neo implemented IO modules:** https://neo.readthedocs.io/en/stable/iolist.html
- **S5 — PyNWB extracellular electrophysiology:** https://pynwb.readthedocs.io/en/stable/tutorials/domain/ecephys.html
- **S6 — MNE MEG import guide:** https://mne.tools/stable/auto_tutorials/io/10_reading_meg_data.html
- **S7 — BIDS events:** https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/events.html
- **S8 — LSL time synchronization:** https://labstreaminglayer.readthedocs.io/info/time_synchronization.html
- **S9 — NiBabel format reference:** https://nipy.org/nibabel/reference/nibabel.html
- **S10 — NiBabel NIfTI scaling/affines:** https://nipy.org/nibabel/nifti_images.html
- **S11 — NiBabel voxel orientation:** https://nipy.org/nibabel/image_orientation.html
- **S12 — dcm2niix:** https://github.com/rordenlab/dcm2niix
- **S13 — BIDS MRI/diffusion metadata:** https://bids-specification.readthedocs.io/en/stable/modality-specific-files/magnetic-resonance-imaging-data.html
- **S14 — SNIRF specification:** https://fnirs.github.io/snirf/
- **S15 — MNE SNIRF reader:** https://mne.tools/stable/generated/mne.io.read_raw_snirf.html
- **S16 — MNE fNIRS import guide:** https://mne.tools/stable/auto_tutorials/io/30_reading_fnirs_data.html
- **S17 — MNE internal units and channel types:** https://mne.tools/stable/documentation/implementation.html
- **S18 — BIDS physiological recordings:** https://bids-specification.readthedocs.io/en/stable/modality-specific-files/physiological-recordings.html
- **S19 — MNE eye-tracking import:** https://mne.tools/stable/auto_tutorials/io/70_reading_eyetracking_data.html
- **S20 — NumPy load and object-array security:** https://numpy.org/doc/stable/reference/generated/numpy.load.html
- **S21 — BIDS EEG files:** https://bids-specification.readthedocs.io/en/stable/modality-specific-files/electroencephalography.html
- **S22 — MNE-LSL StreamLSL:** https://mne.tools/mne-lsl/stable/generated/api/mne_lsl.stream.StreamLSL.html
- **S23 — BrainFlow boards, replay and stream layouts:** https://brainflow.readthedocs.io/en/stable/SupportedBoards.html
- **S24 — FieldTrip buffer protocol:** https://www.fieldtriptoolbox.org/development/realtime/buffer_protocol/
- **S25 — rt-cloud BIDS/DICOM streaming:** https://rt-cloud.readthedocs.io/en/latest/autoapi/rtCommon/bidsInterface/index.html
