import numpy as np
import pytest
from neuroscope.errors import ImportProblem
from neuroscope.readers.bids import read


def test_bids_meg_units_and_events(tmp_path):
    mne = pytest.importorskip('mne')
    mb = pytest.importorskip('mne_bids')
    values = np.vstack([np.linspace(-1e-12,1e-12,100), np.linspace(2e-12,3e-12,100)])
    raw = mne.io.RawArray(values,mne.create_info(['MEG0111','MEG0121'],100,['mag','mag']),verbose='ERROR')
    raw.set_annotations(mne.Annotations([.3],[.1],['target']))
    bp = mb.BIDSPath(root=tmp_path,subject='01',task='test',datatype='meg')
    mb.write_raw_bids(raw,bp,format='FIF',allow_preload=True,overwrite=True,verbose='ERROR')
    got = read(tmp_path,{'seconds':1})
    assert got['kind']=='timeseries'
    data=got['data']
    assert data['channel_units']==['T','T']
    assert data['type']=='MEG'
    np.testing.assert_allclose(data['values'],values,rtol=1e-6,atol=1e-19)
    assert data['events'][0]['time']==pytest.approx(.3)
    assert data['events'][0]['label']=='target'
    assert data['meta']['reader']=='mne_bids.read_raw_bids'
    assert data['meta']['bids_version']


def test_bids_requires_descriptor(tmp_path):
    with pytest.raises(ImportProblem):
        read(tmp_path,{})


def test_bids_derivative_not_raw(tmp_path):
    (tmp_path/'dataset_description.json').write_text('{"BIDSVersion":"1.10.0","DatasetType":"derivative"}')
    with pytest.raises(ImportProblem,match='derivative'):
        read(tmp_path,{})
