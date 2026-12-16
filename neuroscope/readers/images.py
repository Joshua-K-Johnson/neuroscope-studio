"""Image/surface import through NiBabel; no guessed fMRI or anatomical meaning."""
from __future__ import annotations

from pathlib import Path
import gzip
import re
import warnings
import numpy as np

from ..errors import ImportProblem, require_module
from ..common import source_receipt, selection

MAX_VOXELS = 4_000_000
MAX_MAPPED_VALUES = 100_000


def _jsonable(value):
    if isinstance(value, np.ndarray): return value.tolist()
    if isinstance(value, np.generic): return value.item()
    if isinstance(value, bytes): return value.decode('utf8', errors='replace')
    return value


def _volume_from_image(img, path, metadata, reader, version, *, extra=None):
    nib = require_module('nibabel')
    shape = tuple(int(x) for x in img.shape)
    if len(shape) not in (3, 4):
        raise ImportProblem(f'Image shape {shape} is not a scalar 3D/4D volume. Vector/tensor and other higher-dimensional images need an explicit domain view.', 'unsupported_variant')
    if img.get_data_dtype().kind not in 'biuf':
        raise ImportProblem('Complex, RGB and structured image datatypes require their corresponding semantic views; they are not converted to scalar intensities.', 'unsupported_variant')
    spatial_voxels = int(np.prod(shape[:3]))
    if spatial_voxels > MAX_VOXELS:
        raise ImportProblem(f'The 3D volume has {spatial_voxels:,} voxels, above the {MAX_VOXELS:,}-voxel local JSON preview limit. Use a validated cropped/downsampled derivative or a chunked viewer; this service does not silently decimate.', 'preview_limit')
    nt = shape[3] if len(shape) == 4 else 1
    start_volume = int(metadata.get('volume_start', 0))
    requested_volumes = int(metadata.get('volumes', 1))
    if start_volume < 0 or start_volume >= nt or requested_volumes < 1:
        raise ImportProblem('volume_start/volumes do not select a valid image interval.')
    count = min(nt - start_volume, requested_volumes, max(1, MAX_VOXELS//spatial_voxels))
    original_affine = np.asarray(img.affine, dtype=float)
    if original_affine.shape != (4, 4) or not np.isfinite(original_affine).all() or abs(np.linalg.det(original_affine[:3, :3])) < 1e-12:
        raise ImportProblem('The image affine is missing, nonfinite or singular. Anatomical coordinates cannot be inferred.')
    header = img.header
    verified = True
    qcode = scode = None
    qmatrix = smatrix = None
    if hasattr(header, 'get_sform'):
        smatrix, scode = header.get_sform(coded=True)
        qmatrix, qcode = header.get_qform(coded=True)
        verified = int(scode or 0) > 0 or int(qcode or 0) > 0
    native_axes = list(nib.aff2axcodes(original_affine))
    # Slice before canonicalization: do not materialize a whole long 4D scan.
    selected = img.slicer[:, :, :, start_volume:start_volume+count] if len(shape) == 4 else img
    canonical = nib.as_closest_canonical(selected)
    data = canonical.get_fdata(dtype=np.float64, caching='unchanged')
    if not np.isfinite(data).all():
        raise ImportProblem('Image voxels contain NaN/Inf. A defined missing-value policy is needed before visualization.', 'nonfinite_data')
    if data.ndim == 3:
        data = data[..., np.newaxis]
    axes = list(nib.aff2axcodes(canonical.affine))
    oblique = bool(np.any(nib.affines.obliquity(canonical.affine) > 1e-3))
    try: spatial_unit, temporal_unit = header.get_xyzt_units()
    except AttributeError: spatial_unit, temporal_unit = 'unknown', 'unknown'
    zooms = tuple(float(x) for x in header.get_zooms())
    dt = zooms[3] if len(zooms) >= 4 else None
    time_scale = {'sec': 1., 'msec': .001, 'usec': .000001}.get(temporal_unit)
    tr_seconds = dt*time_scale if dt is not None and time_scale is not None else None
    try:
        intent, intent_params, intent_name = header.get_intent()
    except AttributeError:
        intent, intent_params, intent_name = None, (), None
    notes = []
    if not verified:
        notes.append('Neither qform nor sform has an anatomical code. Only fallback voxel coordinates are known; anatomical slice labels are unverified.')
    if oblique:
        notes.append('Canonical voxel axes remain oblique. Reordering does not reslice into true orthogonal anatomical planes.')
    if nt > 1:
        notes.append('A fourth axis does not by itself imply BOLD fMRI; confirm acquisition and intent metadata.')
    if count < nt:
        notes.append(f'Returned volumes {start_volume}–{start_volume+count-1} of {nt}; all spatial voxels of those volumes are retained without resampling.')
    if spatial_unit == 'unknown':
        notes.append('The image header does not declare physical spatial units.')
    meta = source_receipt(path, reader, version, format=type(img).__name__,
                          source_shape=list(shape), source_dtype=str(img.get_data_dtype()),
                          source_affine=original_affine.tolist(), orientation_verified=verified,
                          native_orientation=native_axes, canonical_orientation=axes, oblique=oblique,
                          coordinate_frame='scanner/anatomical RAS+ as coded in header' if verified else None,
                          spatial_unit=spatial_unit, temporal_unit=temporal_unit, repetition_time_seconds=tr_seconds,
                          qform_code=int(qcode) if qcode is not None else None,
                          sform_code=int(scode) if scode is not None else None,
                          qform=np.asarray(qmatrix).tolist() if qmatrix is not None else None,
                          sform=np.asarray(smatrix).tolist() if smatrix is not None else None,
                          chosen_affine_source=('sform' if scode else 'qform' if qcode else 'fallback') if hasattr(header, 'get_sform') else 'format header',
                          intent={'name': str(intent), 'parameters': list(map(float, intent_params)), 'label': str(intent_name)},
                          scaling={'applied_by': 'NiBabel array proxy/get_fdata', 'slope': float(getattr(img.dataobj, 'slope', 1) or 1),
                                   'intercept': float(getattr(img.dataobj, 'inter', 0) or 0)},
                          transforms=['header slope/intercept applied', 'voxel axes reordered/flipped to closest RAS+; no spatial interpolation'],
                          modality=metadata.get('modality', 'MRI/volume'),
                          window={'volume_start': start_volume, 'volume_stop': start_volume+count,
                                  'source_volumes': nt, 'is_preview': count < nt, 'spatial_resampling': False},
                          warnings=notes, **(extra or {}))
    return {'kind': 'volume', 'volume': {'source': Path(path).name, 'dims': list(data.shape),
            'values': data.ravel(order='F').tolist(), 'flatten_order': 'F',
            'affine': np.asarray(canonical.affine).tolist(), 'orientation': axes if verified else None,
            'slice': data.shape[2]//2, 'volume': 0, 'meta': meta}, 'warnings': notes}


def _axis_summary(axis):
    name = type(axis).__name__
    result = {'type': name, 'size': len(axis)}
    if name == 'SeriesAxis':
        result.update(start=float(axis.start), step=float(axis.step), unit=str(axis.unit))
    elif name in ('ScalarAxis', 'LabelAxis'):
        result['names'] = [str(x) for x in axis.name[:100]]
        result['names_preview'] = len(axis) > 100
        if name == 'LabelAxis':
            result['label_tables'] = [{str(key): {'name': value[0], 'rgba': list(value[1])} for key, value in table.items()} for table in axis.label[:10]]
    elif name in ('BrainModelAxis', 'ParcelsAxis'):
        if getattr(axis, 'volume_shape', None) is not None: result['volume_shape'] = list(axis.volume_shape)
        if getattr(axis, 'affine', None) is not None: result['affine'] = np.asarray(axis.affine).tolist()
        result['surface_vertices'] = {str(k): int(v) for k, v in getattr(axis, 'nvertices', {}).items()}
        if name == 'BrainModelAxis':
            result['structures'] = [{'name': str(structure), 'start': sl.start or 0, 'stop': sl.stop or len(axis), 'count': len(model)} for structure, sl, model in axis.iter_structures()]
        else:
            result['names'] = [str(x) for x in axis.name[:100]]
    return result


def _cifti(img, path):
    nib = require_module('nibabel')
    axes = [_axis_summary(img.header.get_axis(i)) for i in range(len(img.shape))]
    sizes = list(img.shape)
    # Keep each axis and identify the exact rectangular preview, never flatten it into electrodes.
    preview_shape = sizes[:]
    remaining = MAX_MAPPED_VALUES
    for i in range(len(preview_shape)-1, -1, -1):
        preview_shape[i] = min(sizes[i], max(1, remaining))
        remaining = max(1, remaining//preview_shape[i])
    slices = tuple(slice(0, k) for k in preview_shape)
    data = np.asanyarray(img.dataobj[slices])
    if data.dtype.kind not in 'biuf' or not np.isfinite(data).all():
        raise ImportProblem('CIFTI preview must be finite real numeric data.')
    notes = ['CIFTI dimensions are typed brain models/parcels/scalars/series, not a conventional voxel volume or scalp channels. The current UI provides a metadata and bounded-value preview.']
    meta = source_receipt(path, 'nibabel.load (CIFTI-2)', nib.__version__, format='CIFTI-2',
                          source_shape=sizes, preview_shape=preview_shape, is_preview=preview_shape != sizes,
                          coordinate_frame='CIFTI typed axes', warnings=notes)
    return {'kind': 'grayordinates', 'grayordinates': {'source': Path(path).name, 'axes': axes,
            'shape': sizes, 'preview_shape': preview_shape, 'values': data.tolist(), 'meta': meta}, 'warnings': notes}


def _gifti(img, path):
    nib = require_module('nibabel')
    arrays = []
    budget = MAX_MAPPED_VALUES
    for i, arr in enumerate(img.darrays):
        data = np.asarray(arr.data)
        take = min(data.size, max(0, budget))
        budget -= take
        coords = arr.coordsys
        arrays.append({'index': i, 'intent_code': int(arr.intent),
                       'intent': str(nib.nifti1.intent_codes.label[arr.intent]), 'shape': list(data.shape),
                       'datatype': str(data.dtype), 'metadata': dict(arr.meta),
                       'coordinate_system': {'dataspace': int(coords.dataspace), 'xformspace': int(coords.xformspace), 'xform': coords.xform.tolist()} if coords else None,
                       'preview_values': data.ravel()[:take].tolist(), 'returned_values': take,
                       'is_preview': take < data.size})
    notes = ['GIFTI pointsets, triangles, metrics and labels retain their intent and coordinate-system metadata. The current UI does not perform cortical inference from these arrays.']
    meta = source_receipt(path, 'nibabel.load (GIFTI)', nib.__version__, format='GIFTI', metadata=dict(img.meta), warnings=notes)
    return {'kind': 'surface', 'surface': {'source': Path(path).name, 'arrays': arrays,
            'label_table': [{'key': int(label.key), 'label': str(label.label), 'rgba': [label.red, label.green, label.blue, label.alpha]} for label in img.labeltable.labels],
            'meta': meta}, 'warnings': notes}


def read(path, metadata):
    nib = require_module('nibabel')
    p = Path(path)
    if p.name.lower().endswith(('.gii', '.gii.gz')):
        # Never let an uploaded XML point at an arbitrary local binary file.
        with (gzip.open(p, 'rt') if p.name.lower().endswith('.gz') else p.open('r')) as f:
            prefix = f.read(256 * 1024 * 1024)
        if re.search(r'ExternalFileName\s*=\s*[\"\']\s*[^\"\'\s]', prefix, re.I):
            raise ImportProblem('External-binary GIFTI needs a bundled, validated conversion to embedded GIFTI before upload.', 'unsafe_companion')
    try:
        img = nib.load(str(path), mmap=True)
    except Exception as exc:
        raise ImportProblem(f'NiBabel could not decode this image: {exc}', 'reader_rejected') from exc
    if isinstance(img, nib.Cifti2Image): return _cifti(img, path)
    if isinstance(img, nib.gifti.GiftiImage): return _gifti(img, path)
    return _volume_from_image(img, path, metadata, 'nibabel.load/get_fdata/as_closest_canonical', nib.__version__)


def read_tractogram(path, metadata):
    nib = require_module('nibabel')
    try:
        loaded = nib.streamlines.load(str(path), lazy_load=True)
        tracts = loaded.tractogram.to_world(lazy=True)
        out, points = [], 0
        # Traverse one past the cap solely to disclose a partial preview.
        preview = False
        for line in tracts.streamlines:
            arr = np.asarray(line)
            if len(out) >= 1000 or points+len(arr) > 100_000:
                preview = True
                break
            if not np.isfinite(arr).all(): raise ImportProblem('Nonfinite streamline coordinates.')
            out.append(arr.tolist())
            points += len(arr)
    except ImportProblem: raise
    except Exception as exc: raise ImportProblem(f'Tractogram decoder rejected the file: {exc}', 'reader_rejected') from exc
    notes = ['Streamline coordinates were transformed using the file transform to RAS+ millimeters; tractography does not by itself prove anatomical connectivity.']
    return {'kind': 'tractogram', 'tractogram': {'source': Path(path).name, 'streamlines': out,
            'meta': source_receipt(path, 'nibabel.streamlines', nib.__version__, format=type(loaded).__name__,
                                   coordinate_frame='RAS+ mm', returned_streamlines=len(out), is_preview=preview, warnings=notes)}, 'warnings': notes}
