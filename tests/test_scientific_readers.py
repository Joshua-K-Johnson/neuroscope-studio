"""Calibrated synthetic fixtures and failure cases; no human recordings.

These tests check the implemented software contract, not clinical validity or
universal compatibility with every device/format version.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import struct
import zipfile

import numpy as np
import pytest

from neuroscope.dispatch import import_recording
from neuroscope.errors import ImportProblem
from neuroscope.readers.mne_io import edf_header


def write_edf(path, *, bdf=False, rates=(8,8), reserved='', records=2):
    n = len(rates)
    field = lambda value,width: str(value).ljust(width)[:width].encode('latin1')
    version = b'\xffBIOSEMI' if bdf else field('0',8)
    labels = ['EEG Fz','EEG Cz'][:n]
    dmin,dmax = (-8388608,8388607) if bdf else (-32768,32767)
    header = version+field('X',80)+field('Synthetic fixture',80)+field('01.01.24',8)+field('00.00.00',8)+field(256+256*n,8)+field(reserved,44)+field(records,8)+field(1,8)+field(n,4)
    for vals,width in [(labels,16),(['']*n,80),(['uV']*n,8),([-100]*n,8),([100]*n,8),([dmin]*n,8),([dmax]*n,8),(['']*n,80),(rates,8),(['']*n,32)]:
        header += b''.join(field(v,width) for v in vals)
    expected = []
    raw = bytearray(header)
    series = [[int((dmax//2)*np.sin(i*.35+c)) for i in range(records*rate)] for c,rate in enumerate(rates)]
    for r in range(records):
        for c,rate in enumerate(rates):
            for value in series[c][r*rate:(r+1)*rate]:
                raw.extend(int(value).to_bytes(3 if bdf else 2,byteorder='little',signed=True))
    path.write_bytes(raw)
    for values in series:
        expected.append((np.asarray(values)*(200/(dmax-dmin))+(-100-dmin*200/(dmax-dmin)))*1e-6)
    return expected


def test_csv_requires_sampling_and_units(tmp_path):
    (tmp_path/'x.csv').write_text('Fz,Cz\n1,2\n3,4\n')
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='metadata_required'
    out = import_recording(tmp_path,{'fs':100,'units':'uV','modality':'EEG'})
    assert out['data']['values']==[[1.,3.],[2.,4.]]
    assert out['data']['fs']==100
    assert out['data']['channel_units']==['uV','uV']


def test_csv_malformed_rows_are_not_silently_dropped(tmp_path):
    (tmp_path/'x.csv').write_text('Fz,Cz\n1,2\n3\n4,5\n')
    with pytest.raises(ImportProblem,match='Row 3'): import_recording(tmp_path,{'fs':100,'units':'V','modality':'EEG'})


def test_csv_timestamps_keep_gaps_and_time_units(tmp_path):
    (tmp_path/'x.csv').write_text('time_ms,Fz\n1000,1\n1004,2\n1012,3\n1016,4\n')
    out=import_recording(tmp_path,{'units':'uV','modality':'EEG'})
    assert out['data']['fs'] is None
    assert out['data']['meta']['regular_sampling'] is False
    np.testing.assert_allclose(out['data']['timestamps'],[0,.004,.012,.016])
    assert out['data']['meta']['gaps_above_1_5_median']==1
    assert out['data']['values']==[[1.,2.,3.,4.]]


def test_generic_time_column_not_assumed_seconds(tmp_path):
    (tmp_path/'x.csv').write_text('time,Fz\n0,1\n4,2\n8,3\n')
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path,{'units':'V','modality':'EEG'})
    assert 'time_unit' in error.value.fields


def test_json_axes_and_units_required(tmp_path):
    p=tmp_path/'x.json'
    p.write_text(json.dumps({'values':[[1,2],[3,4]],'fs':100,'units':'V','modality':'EEG'}))
    with pytest.raises(ImportProblem,match='orientation'): import_recording(tmp_path)
    out=import_recording(tmp_path,{'layout':'channels_first'})
    assert out['data']['values']==[[1.,2.],[3.,4.]]
    assert out['data']['meta']['preprocessing_applied']==[]


def test_edf_calibration_native_sampling(tmp_path):
    expected=write_edf(tmp_path/'fixture.edf')
    out=import_recording(tmp_path,{'seconds':2})
    assert out['data']['fs']==8
    assert out['data']['channel_units']==['V','V']
    np.testing.assert_allclose(out['data']['values'],expected,atol=1e-12)
    assert out['data']['meta']['window']['sample_rate_changed'] is False
    assert out['data']['meta']['coordinates'] is None


def test_bdf_signed_24bit_calibration(tmp_path):
    expected=write_edf(tmp_path/'fixture.bdf',bdf=True)
    out=import_recording(tmp_path,{'seconds':2})
    np.testing.assert_allclose(out['data']['values'],expected,atol=1e-12)
    assert min(out['data']['values'][1])<0


def test_edf_mixed_rate_requires_group_no_upsampling(tmp_path):
    expected=write_edf(tmp_path/'mixed.edf',rates=(8,4))
    first=import_recording(tmp_path)
    assert first['kind']=='selection'
    assert first['selection']['field']=='rate_group'
    out=import_recording(tmp_path,{'rate_group':'4','seconds':2})
    assert out['data']['fs']==4
    assert len(out['data']['values'])==1
    np.testing.assert_allclose(out['data']['values'][0],expected[1],atol=1e-12)
    assert len(out['data']['meta']['native_sampling_rates'])==2


def test_edf_discontinuity_and_truncation_rejected(tmp_path):
    p=tmp_path/'x.edf'
    write_edf(p,reserved='EDF+D')
    with pytest.raises(ImportProblem,match='Discontinuous'): import_recording(tmp_path)
    write_edf(p)
    p.write_bytes(p.read_bytes()[:-1])
    with pytest.raises(ImportProblem,match='complete data records'): import_recording(tmp_path)


def test_brainvision_scaling_and_markers(tmp_path):
    hdr='''Brain Vision Data Exchange Header File Version 1.0
[Common Infos]
Codepage=UTF-8
DataFile=x.eeg
MarkerFile=x.vmrk
DataFormat=BINARY
DataOrientation=MULTIPLEXED
NumberOfChannels=2
SamplingInterval=4000
[Binary Infos]
BinaryFormat=INT_16
[Channel Infos]
Ch1=Fz,,0.1,µV
Ch2=Cz,,0.2,µV
'''
    (tmp_path/'x.vhdr').write_text(hdr)
    (tmp_path/'x.vmrk').write_text('Brain Vision Data Exchange Marker File, Version 1.0\n[Common Infos]\nDataFile=x.eeg\n[Marker Infos]\nMk1=Stimulus,S 1,51,1,0\n')
    values=np.arange(400,dtype='<i2').reshape(200,2)-200
    (tmp_path/'x.eeg').write_bytes(values.tobytes())
    out=import_recording(tmp_path)
    np.testing.assert_allclose(out['data']['values'],values.T*np.array([.1e-6,.2e-6])[:,None],atol=1e-12)
    assert out['data']['events'][0]['time']==pytest.approx(.2)


def test_brainvision_rejects_escaping_companion(tmp_path):
    (tmp_path/'x.vhdr').write_text('[Common Infos]\nDataFile=../../private.eeg\n')
    with pytest.raises(ImportProblem,match='leaves'): import_recording(tmp_path)


def test_fif_mixed_units_and_nonzero_first_sample(tmp_path):
    mne=pytest.importorskip('mne')
    info=mne.create_info(['Fz','MEG0111','ECG'],100,['eeg','mag','ecg'])
    data=np.array([np.arange(150)*1e-6,np.arange(150)*1e-12,np.arange(150)*2e-6])
    raw=mne.io.RawArray(data,info,first_samp=120,verbose=False)
    raw.set_annotations(mne.Annotations([.2],[.01],['trial']))
    raw.save(tmp_path/'fixture_raw.fif',fmt='double',overwrite=True,verbose=False)
    out=import_recording(tmp_path,{'start':.1,'seconds':1})
    np.testing.assert_allclose(out['data']['values'],data[:,10:110])
    assert out['data']['channel_units']==['V','T','V']
    assert out['data']['type']=='Multimodal'
    assert out['data']['events'][0]['time']==pytest.approx(.1)
    assert out['data']['meta']['native_first_sample']==120


def test_fif_acquisition_gap_not_claimed_uniform(tmp_path):
    mne=pytest.importorskip('mne')
    raw=mne.io.RawArray(np.ones((1,200)),mne.create_info(['Fz'],100,['eeg']),verbose=False)
    raw.set_annotations(mne.Annotations([.5],[.2],['BAD_ACQ_SKIP']))
    raw.save(tmp_path/'gap_raw.fif',overwrite=True,verbose=False)
    out=import_recording(tmp_path)
    assert out['data']['meta']['regular_sampling'] is False
    assert out['data']['meta']['gaps'][0]['label']=='BAD_ACQ_SKIP'


def test_nifti_scaling_signed_values_and_affine(tmp_path):
    nib=pytest.importorskip('nibabel')
    data=np.arange(-12,12,dtype=np.int16).reshape(2,3,4)
    affine=np.diag([-2.,3.,4.,1.]);affine[0,3]=10
    img=nib.Nifti1Image(data,affine)
    img.header.set_xyzt_units('mm')
    img.header.set_slope_inter(2.,-7.)
    nib.save(img,tmp_path/'fixture.nii.gz')
    out=import_recording(tmp_path)
    vol=out['volume']
    assert vol['orientation']==['R','A','S']
    actual=np.asarray(vol['values']).reshape(vol['dims'],order='F')[...,0]
    np.testing.assert_allclose(actual,data[::-1]*2-7)
    np.testing.assert_allclose(vol['affine'],nib.as_closest_canonical(nib.load(tmp_path/'fixture.nii.gz')).affine)
    assert vol['meta']['orientation_verified'] is True
    assert min(vol['values'])<0
    assert vol['meta']['source_affine']==affine.tolist()


def test_nifti_unknown_geometry_and_fourth_axis_not_called_fmri(tmp_path):
    nib=pytest.importorskip('nibabel')
    img=nib.Nifti2Image(np.zeros((2,3,4,5)),np.eye(4))
    img.set_sform(None,code=0);img.set_qform(None,code=0)
    nib.save(img,tmp_path/'fixture.nii')
    out=import_recording(tmp_path)
    assert out['volume']['orientation'] is None
    assert out['volume']['meta']['modality']=='MRI/volume'
    assert out['volume']['meta']['window']['source_volumes']==5
    assert out['volume']['dims'][3]==1
    assert out['volume']['meta']['window']['is_preview'] is True


def test_cifti_typed_axes_not_voxel_volume(tmp_path):
    nib=pytest.importorskip('nibabel')
    series=nib.cifti2.SeriesAxis(0,1.5,3)
    brain=nib.cifti2.BrainModelAxis.from_mask(np.array([1,1,0],bool),name='CortexLeft')
    img=nib.Cifti2Image(np.arange(6).reshape(3,2),header=nib.cifti2.Cifti2Header.from_axes((series,brain)))
    nib.save(img,tmp_path/'fixture.dtseries.nii')
    out=import_recording(tmp_path)
    assert out['kind']=='grayordinates'
    assert out['grayordinates']['axes'][0]['type']=='SeriesAxis'
    assert out['grayordinates']['axes'][0]['step']==1.5
    assert out['grayordinates']['axes'][1]['type']=='BrainModelAxis'
    assert out['grayordinates']['values']==[[0,1],[2,3],[4,5]]


def test_gifti_intents_and_coordinates(tmp_path):
    nib=pytest.importorskip('nibabel')
    pts=nib.gifti.GiftiDataArray(np.array([[0,0,0],[1,0,0],[0,1,0]],dtype=np.float32),intent='NIFTI_INTENT_POINTSET')
    tri=nib.gifti.GiftiDataArray(np.array([[0,1,2]],dtype=np.int32),intent='NIFTI_INTENT_TRIANGLE')
    nib.save(nib.gifti.GiftiImage(darrays=[pts,tri]),tmp_path/'fixture.gii')
    out=import_recording(tmp_path)
    assert out['kind']=='surface'
    assert 'pointset' in out['surface']['arrays'][0]['intent'].lower()
    assert out['surface']['arrays'][1]['shape']==[1,3]


def test_mat_explicit_mapping(tmp_path):
    scipy=pytest.importorskip('scipy')
    from scipy.io import savemat
    source=np.arange(30,dtype=float).reshape(3,10)
    savemat(tmp_path/'fixture.mat',{'signal':source,'labels':np.array(['a','b'])})
    first=import_recording(tmp_path)
    assert first['kind']=='selection'
    out=import_recording(tmp_path,{'variable':'signal','layout':'channels_first','fs':10,'units':'V','modality':'EEG','seconds':1})
    np.testing.assert_equal(out['data']['values'],source)


def test_hdf5_dataset_selection_and_external_link_rejection(tmp_path):
    h5py=pytest.importorskip('h5py')
    p=tmp_path/'fixture.h5'
    with h5py.File(p,'w') as f: f['samples']=np.arange(20).reshape(10,2)
    first=import_recording(tmp_path)
    assert first['selection']['field']=='dataset'
    out=import_recording(tmp_path,{'dataset':'samples','layout':'samples_first','fs':10,'units':'V','modality':'ECG'})
    assert out['data']['values'][0]==[0.,2.,4.,6.,8.,10.,12.,14.,16.,18.]
    with h5py.File(p,'w') as f: f['external']=h5py.ExternalLink('/not/allowed.h5','data')
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='unsafe_companion'


def test_numpy_no_pickle_and_explicit_layout(tmp_path):
    p=tmp_path/'fixture.npy'
    np.save(p,np.arange(12).reshape(2,6))
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='metadata_required'
    out=import_recording(tmp_path,{'fs':10,'layout':'channels_first','units':'V','modality':'EEG'})
    assert out['data']['values'][1]==[6.,7.,8.,9.,10.,11.]
    np.save(p,{'preprocessed_eeg_data':np.zeros((1,2,3))})
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='unsafe_pickle'


def test_xdf_semantic_selection_and_no_clock_jitter_invention(tmp_path,monkeypatch):
    pyxdf=pytest.importorskip('pyxdf')
    # Test our adapter contract independently of the upstream binary decoder.
    (tmp_path/'fixture.xdf').write_bytes(b'semantic mock, not binary decoder coverage')
    streams=[
        {'info':{'stream_id':['1'],'name':['EEG source'],'type':['EEG'],'nominal_srate':['250'],'channel_count':['1'],'channel_format':['float32'],
                 'desc':[{'channels':[{'channel':[{'label':['Fz'],'unit':['uV'],'type':['eeg']}]}]}]},
         'time_stamps':np.array([10.,10.004,10.012,10.016]),'time_series':np.array([[1],[2],[3],[4]])},
        {'info':{'stream_id':['2'],'name':['Markers'],'type':['Markers'],'nominal_srate':['0'],'channel_count':['1'],'channel_format':['string']},
         'time_stamps':np.array([10.,11.]),'time_series':[['stim'],['stop']]}]
    def fake(path,**kwargs):
        assert kwargs==dict(synchronize_clocks=False,handle_clock_resets=False,dejitter_timestamps=False)
        return streams,{}
    monkeypatch.setattr(pyxdf,'load_xdf',fake)
    assert import_recording(tmp_path)['selection']['field']=='stream_id'
    out=import_recording(tmp_path,{'stream_id':'1'})
    assert out['data']['meta']['regular_sampling'] is False
    assert out['data']['meta']['dejitter_applied'] is False
    assert out['data']['channel_units']==['uV']
    marks=import_recording(tmp_path,{'stream_id':'2'})
    assert marks['kind']=='events'
    assert marks['events'][1]['time']==1.


def test_nwb_electrical_conversion_and_clock_reference(tmp_path):
    pynwb=pytest.importorskip('pynwb')
    from pynwb import NWBFile,NWBHDF5IO
    from pynwb.ecephys import ElectricalSeries
    session=datetime(2024,1,2,tzinfo=timezone.utc)
    reference=session-timedelta(hours=1)
    nwb=NWBFile('fixture','fixture-id',session,timestamps_reference_time=reference)
    device=nwb.create_device('amplifier')
    group=nwb.create_electrode_group('group','fixture','cortex',device)
    for i in range(2): nwb.add_electrode(id=100+i,x=float(i),y=0.,z=.02,imp=-1.,location='synthetic',filtering='none',group=group)
    region=nwb.create_electrode_table_region([0,1],'fixture channels')
    values=np.array([[1,2],[3,4],[5,6],[7,8]],dtype=np.int16)
    nwb.add_acquisition(ElectricalSeries(name='signal',data=values,electrodes=region,starting_time=12.5,rate=10.,conversion=.001,offset=.5,channel_conversion=[2.,3.]))
    p=tmp_path/'fixture.nwb'
    with NWBHDF5IO(str(p),'w') as io: io.write(nwb)
    out=import_recording(tmp_path)
    np.testing.assert_allclose(out['data']['values'],(values*.001*np.array([2,3])[None,:]+.5).T)
    assert out['data']['channels']==['electrode_100','electrode_101']
    assert out['data']['meta']['time_origin']['timestamps_reference_time']==reference.isoformat()
    assert out['data']['meta']['time_origin']['preview_origin_seconds']==12.5


def test_nwb_text_timeseries_not_coerced_to_physiology(tmp_path):
    from pynwb import NWBFile,NWBHDF5IO,TimeSeries
    nwb=NWBFile('fixture','fixture-id',datetime(2024,1,2,tzinfo=timezone.utc))
    nwb.add_acquisition(TimeSeries(name='task codes',data=np.array(['1','2','3']),unit='n/a',starting_time=0.,rate=10.))
    p=tmp_path/'fixture.nwb'
    with NWBHDF5IO(str(p),'w') as io: io.write(nwb)
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='unsupported_variant'


def test_nwb_spikes_stay_event_times(tmp_path):
    from pynwb import NWBFile,NWBHDF5IO
    nwb=NWBFile('fixture','fixture-id',datetime(2024,1,2,tzinfo=timezone.utc))
    nwb.add_unit(id=5,spike_times=[.1,.2,.4])
    p=tmp_path/'fixture.nwb'
    with NWBHDF5IO(str(p),'w') as io: io.write(nwb)
    out=import_recording(tmp_path)
    assert out['kind']=='spikes'
    assert out['spikes']['units'][0]['id']==5
    assert out['spikes']['units'][0]['spike_times_seconds']==[.1,.2,.4]


def make_dicom(path,z,series_uid,*,position=None,frames=1):
    import pydicom
    from pydicom.dataset import FileDataset,FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian,MRImageStorage,generate_uid
    file_meta=FileMetaDataset()
    file_meta.TransferSyntaxUID=ExplicitVRLittleEndian
    file_meta.MediaStorageSOPClassUID=MRImageStorage
    file_meta.MediaStorageSOPInstanceUID=generate_uid()
    file_meta.ImplementationClassUID=generate_uid()
    ds=FileDataset(str(path),{},file_meta=file_meta,preamble=b'\0'*128)
    ds.SOPClassUID=MRImageStorage;ds.SOPInstanceUID=file_meta.MediaStorageSOPInstanceUID
    ds.SeriesInstanceUID=series_uid;ds.SeriesNumber=1;ds.Modality='MR'
    ds.FrameOfReferenceUID='1.2.826.0.1.3680043.8.498.12345'
    ds.ImageOrientationPatient=[1.,0.,0.,0.,1.,0.]
    ds.ImagePositionPatient=position if position is not None else [0.,0.,float(z*5)]
    ds.PixelSpacing=[2.,3.];ds.Rows=2;ds.Columns=3
    ds.SamplesPerPixel=1;ds.PhotometricInterpretation='MONOCHROME2'
    ds.BitsAllocated=16;ds.BitsStored=16;ds.HighBit=15;ds.PixelRepresentation=1
    ds.RescaleSlope=2.;ds.RescaleIntercept=-10.
    pixels=np.arange(-3,3,dtype='<i2').reshape(2,3)+z
    ds.PixelData=pixels.tobytes()
    if frames!=1: ds.NumberOfFrames=frames
    ds.save_as(path,enforce_file_format=True)
    return pixels


def test_dicom_physical_slice_sort_signed_scaling_and_ras(tmp_path):
    from pydicom.uid import generate_uid
    uid=generate_uid()
    p1=make_dicom(tmp_path/'a.dcm',1,uid)
    p0=make_dicom(tmp_path/'z.dcm',0,uid)
    out=import_recording(tmp_path)
    v=out['volume'];actual=np.asarray(v['values']).reshape(v['dims'],order='F')[...,0]
    expected=np.stack([p0.T,p1.T],axis=2)[::-1,::-1,:]*2-10
    np.testing.assert_allclose(actual,expected)
    assert v['orientation']==['R','A','S']
    assert v['meta']['dicom']['image_count']==2
    assert min(v['values'])<0


def test_dicom_repeated_positions_and_enhanced_rejected(tmp_path):
    from pydicom.uid import generate_uid
    uid=generate_uid()
    make_dicom(tmp_path/'a.dcm',0,uid)
    make_dicom(tmp_path/'b.dcm',0,uid)
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='ambiguous_series'
    make_dicom(tmp_path/'b.dcm',1,uid,frames=2)
    with pytest.raises(ImportProblem,match='multiframe'): import_recording(tmp_path)


def test_file_extensions_are_not_universal_acceptance(tmp_path):
    (tmp_path/'x.gdf').write_bytes(b'not a gdf')
    with pytest.raises(ImportProblem) as error: import_recording(tmp_path)
    assert error.value.code=='unsupported_variant'


def test_snirf_continuous_wave_metadata_and_values(tmp_path):
    h5py=pytest.importorskip('h5py')
    p=tmp_path/'fixture.snirf'
    values=np.arange(200,dtype=float).reshape(100,2)+1
    with h5py.File(p,'w') as f:
        f['formatVersion']=np.bytes_('1.1')
        n=f.create_group('nirs')
        tags=n.create_group('metaDataTags')
        for key,value in {'SubjectID':'fixture','MeasurementDate':'2024-01-01','MeasurementTime':'00:00:00Z','LengthUnit':'m','TimeUnit':'s','FrequencyUnit':'Hz'}.items(): tags[key]=np.bytes_(value)
        probe=n.create_group('probe')
        probe['wavelengths']=[760.,850.]
        probe['sourcePos3D']=[[0.,0.,0.]]
        probe['detectorPos3D']=[[.03,0.,0.]]
        probe['sourceLabels']=np.array([b'S1'])
        probe['detectorLabels']=np.array([b'D1'])
        data=n.create_group('data1')
        data['dataTimeSeries']=values
        data['time']=np.arange(100)/10
        for i in (1,2):
            ml=data.create_group('measurementList'+str(i))
            ml['sourceIndex']=1;ml['detectorIndex']=1;ml['wavelengthIndex']=i;ml['dataType']=1;ml['dataTypeIndex']=1
    out=import_recording(tmp_path)
    assert out['kind']=='timeseries'
    assert out['data']['type']=='fNIRS'
    assert out['data']['fs']==pytest.approx(10)
    np.testing.assert_allclose(out['data']['values'],values.T)
    assert out['data']['channel_types']==['fnirs_cw_amplitude','fnirs_cw_amplitude']


def test_fif_epochs_remain_epochs(tmp_path):
    import mne
    info=mne.create_info(['Fz','Cz'],100,['eeg','eeg'])
    values=np.arange(2*2*21,dtype=float).reshape(2,2,21)*1e-6
    epochs=mne.EpochsArray(values,info,tmin=-.1,events=np.array([[0,0,1],[100,0,2]]),event_id={'a':1,'b':2},baseline=None,verbose=False)
    epochs.save(tmp_path/'fixture_epo.fif',fmt='double',overwrite=True,verbose=False)
    out=import_recording(tmp_path)
    assert out['kind']=='epochs'
    np.testing.assert_allclose(out['epochs']['values'],values)
    assert out['epochs']['times'][0]==pytest.approx(-.1)
    assert out['epochs']['event_id']=={'a':1,'b':2}


def test_fif_evoked_conditions_are_explicit(tmp_path):
    import mne
    info=mne.create_info(['Fz'],100,['eeg'])
    a=mne.EvokedArray(np.arange(21,dtype=float)[None,:]*1e-6,info,tmin=-.1,nave=10,comment='A')
    b=mne.EvokedArray(np.arange(21,dtype=float)[None,:]*-1e-6,info,tmin=-.1,nave=20,comment='B')
    mne.write_evokeds(tmp_path/'fixture_ave.fif',[a,b],overwrite=True,verbose=False)
    pick=import_recording(tmp_path)
    assert pick['selection']['field']=='condition'
    out=import_recording(tmp_path,{'condition':'1'})
    assert out['kind']=='evoked'
    assert out['evoked']['nave']==20
    np.testing.assert_allclose(out['evoked']['values'],b.data,rtol=1e-6)


def test_eeglab_external_companion_blocked_before_reader(tmp_path):
    from scipy.io import savemat
    from neuroscope.readers.mne_io import validate_companions
    p=tmp_path/'external.set'
    savemat(p,{'EEG':{'data':'../../private.fdt','nbchan':1,'pnts':100,'trials':1,'srate':100.}})
    with pytest.raises(ImportProblem) as error: validate_companions(p,'eeglab',tmp_path)
    assert error.value.code=='unsafe_companion'


def test_split_fif_external_reference_blocked_before_reader(tmp_path):
    from mne._fiff.write import start_file,end_file,start_block,end_block,write_int,write_string
    from mne._fiff.constants import FIFF
    from neuroscope.readers.mne_io import validate_companions
    p=tmp_path/'external_raw.fif'
    fid=start_file(p)
    start_block(fid,FIFF.FIFFB_REF)
    write_int(fid,FIFF.FIFF_REF_ROLE,FIFF.FIFFV_ROLE_NEXT_FILE)
    write_string(fid,FIFF.FIFF_REF_FILE_NAME,'../../private_raw.fif')
    end_block(fid,FIFF.FIFFB_REF)
    end_file(fid)
    with pytest.raises(ImportProblem) as error: validate_companions(p,'fif',tmp_path)
    assert error.value.code=='unsafe_companion'
