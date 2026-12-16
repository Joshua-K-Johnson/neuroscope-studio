"""Conservative classic, single-frame MR/CT DICOM series reader.

Enhanced/mosaic/irregular/multiple-timepoint series are deliberately refused and
must use an established DICOM converter such as dcm2niix.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np

from ..errors import ImportProblem, require_module
from ..common import require_choice
from .images import _volume_from_image, MAX_VOXELS


def read(paths, metadata):
    pydicom = require_module('pydicom')
    nib = require_module('nibabel')
    groups = {}
    for p in paths:
        try:
            ds = pydicom.dcmread(str(p), stop_before_pixels=True)
        except Exception as exc: raise ImportProblem(f'DICOM header could not be read for {Path(p).name}: {exc}', 'reader_rejected') from exc
        uid = str(getattr(ds, 'SeriesInstanceUID', ''))
        if not uid: raise ImportProblem('DICOM image is missing SeriesInstanceUID.')
        groups.setdefault(uid, []).append((p, ds))
    options = [{'id': uid, 'label': f'{items[0][1].get("Modality", "unknown")} · series {items[0][1].get("SeriesNumber", "?")} · {len(items)} files',
                'metadata': {'series_uid': uid, 'images_supplied': len(items), 'modality': str(items[0][1].get('Modality', 'unknown'))}} for uid, items in groups.items()]
    if len(groups) > 1 or metadata.get('series_uid') is not None:
        need = require_choice(metadata, 'series_uid', options, 'Select one DICOM series. Different series/contrasts are never combined by filename order.')
        if need: return need
        selected = groups[str(metadata['series_uid'])]
    else: selected = next(iter(groups.values()))
    if len(selected) < 2:
        raise ImportProblem('This volumetric DICOM adapter requires at least two classic single-frame images from one complete series. Use a 2D image viewer or a validated converter for a single image.', 'unsupported_variant')
    entries = []
    for p, ds in selected:
        if ds.get('Modality') not in ('MR', 'CT'):
            raise ImportProblem('This DICOM adapter is limited to classic MR/CT scalar image series.', 'unsupported_variant')
        if int(ds.get('NumberOfFrames', 1)) != 1 or hasattr(ds, 'PerFrameFunctionalGroupsSequence'):
            raise ImportProblem('Enhanced/multiframe DICOM needs a validated converter such as dcm2niix; frames are not guessed to be slices.', 'unsupported_variant')
        if 'MOSAIC' in '\\'.join(map(str, ds.get('ImageType', []))).upper():
            raise ImportProblem('Siemens mosaic DICOM needs a vendor-aware converter such as dcm2niix.', 'unsupported_variant')
        if int(ds.get('SamplesPerPixel', 1)) != 1 or str(ds.get('PhotometricInterpretation', '')) not in ('MONOCHROME1', 'MONOCHROME2'):
            raise ImportProblem('Color/multisample DICOM is not a scalar volume.', 'unsupported_variant')
        try:
            orient = np.asarray(ds.ImageOrientationPatient, dtype=float)
            position = np.asarray(ds.ImagePositionPatient, dtype=float)
            spacing = np.asarray(ds.PixelSpacing, dtype=float)
            shape = (int(ds.Rows), int(ds.Columns))
        except (AttributeError, ValueError, TypeError) as exc:
            raise ImportProblem('DICOM lacks usable ImageOrientationPatient/ImagePositionPatient/PixelSpacing geometry.') from exc
        if orient.shape != (6,) or position.shape != (3,) or spacing.shape != (2,) or not np.isfinite(np.r_[orient, position, spacing]).all() or np.any(spacing<=0):
            raise ImportProblem('Invalid DICOM image geometry.')
        if not np.isclose(np.linalg.norm(orient[:3]), 1, atol=1e-4) or not np.isclose(np.linalg.norm(orient[3:]), 1, atol=1e-4) or not np.isclose(np.dot(orient[:3],orient[3:]), 0, atol=1e-4):
            raise ImportProblem('DICOM orientation cosines are invalid.')
        expected = int(ds.get('ImagesInAcquisition', 0) or 0)
        if expected > len(selected):
            raise ImportProblem(f'DICOM metadata expects {expected} images but only {len(selected)} were supplied.', 'missing_companion')
        entries.append((p, ds, orient, position, spacing, shape))
    _, first, orientation, _, spacing, shape = entries[0]
    frame_uid = str(first.get('FrameOfReferenceUID', ''))
    for _, ds, ori, _, sp, shp in entries:
        if not np.allclose(orientation, ori, atol=1e-5) or not np.allclose(spacing, sp, atol=1e-6) or shp != shape or str(ds.get('FrameOfReferenceUID', '')) != frame_uid:
            raise ImportProblem('DICOM images have inconsistent orientation, pixel spacing, shape or frame of reference.', 'inconsistent_geometry')
    normal = np.cross(orientation[:3], orientation[3:])
    entries.sort(key=lambda x: float(np.dot(x[3], normal)))
    projections = np.asarray([np.dot(x[3], normal) for x in entries])
    if np.any(np.diff(projections) <= 1e-5):
        raise ImportProblem('Repeated slice positions imply duplicate images or multiple time/echo points. Use dcm2niix or explicitly split acquisitions; this importer does not guess the fourth axis.', 'ambiguous_series')
    positions = np.asarray([x[3] for x in entries])
    delta = np.diff(positions, axis=0)
    if not np.allclose(delta, delta[0], rtol=1e-3, atol=1e-3):
        raise ImportProblem('Nonuniform slice positions: possible missing slices or irregular geometry. No slices are interpolated silently.', 'inconsistent_geometry')
    if int(np.prod(shape))*len(entries) > MAX_VOXELS:
        raise ImportProblem('Decoded DICOM volume exceeds the local voxel limit; use a bounded validated derivative.', 'preview_limit')
    from pydicom.pixels import apply_modality_lut
    arrays = []
    for p, _, *_ in entries:
        try:
            ds = pydicom.dcmread(str(p))
            pixel = apply_modality_lut(ds.pixel_array, ds)
        except Exception as exc:
            raise ImportProblem(f'DICOM pixel decoding/calibration failed; a transfer-syntax codec or converter may be required: {exc}', 'reader_rejected') from exc
        arrays.append(np.asarray(pixel, dtype=np.float64).T)
    data = np.stack(arrays, axis=2)  # x=columns, y=rows, z=slice position
    affine_lps = np.eye(4)
    affine_lps[:3, 0] = orientation[:3]*spacing[1]
    affine_lps[:3, 1] = orientation[3:]*spacing[0]
    affine_lps[:3, 2] = delta[0]
    affine_lps[:3, 3] = positions[0]
    affine_ras = np.diag([-1., -1., 1., 1.]) @ affine_lps
    img = nib.Nifti1Image(data, affine_ras)
    img.header.set_xyzt_units('mm')
    img.set_sform(affine_ras, code=1)
    img.set_qform(affine_ras, code=1)
    result = _volume_from_image(img, entries[0][0], {**metadata, 'modality': str(first.Modality)},
                               'pydicom classic series + nibabel geometry', pydicom.__version__,
                               extra={'dicom': {'series_uid': str(first.SeriesInstanceUID), 'image_count': len(entries),
                                                'sort': 'ImagePositionPatient projected onto slice normal',
                                                'pixel_calibration': 'DICOM modality LUT/rescale applied per image',
                                                'geometry_lps_to_ras': True,
                                                'completeness': 'known count and geometric consistency checked; missing end slices cannot be ruled out without an acquisition manifest'},
                                      'source_files': [Path(x[0]).name for x in entries]})
    result['warnings'].append('Only classic single-frame scalar MR/CT series are handled. Missing leading/trailing slices cannot be detected without an acquisition manifest. Use dcm2niix for vendor-specific MRI/fMRI/diffusion metadata and advanced series.')
    return result
