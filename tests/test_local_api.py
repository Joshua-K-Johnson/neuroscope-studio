from pathlib import Path
import io
import json
import zipfile
import pytest
from fastapi.testclient import TestClient
from neuroscope.server import create_app


def test_api_same_origin_import_and_metadata_errors():
    client=TestClient(create_app())
    assert client.get('/api/health').status_code==200
    caps=client.get('/api/capabilities').json()
    assert caps['universal_support'] is False
    assert any(c['implemented'] is False for c in caps['capabilities'])
    response=client.post('/api/import',files=[('files',('x.csv',b'Fz,Cz\n1,2\n3,4\n','text/csv'))])
    assert response.status_code==422
    assert response.json()['error']['code']=='metadata_required'
    response=client.post('/api/import',files=[('files',('x.csv',b'Fz,Cz\n1,2\n3,4\n','text/csv'))],data={'metadata':json.dumps({'fs':100,'units':'uV','modality':'EEG'})})
    assert response.status_code==200,response.text
    assert response.json()['data']['values']==[[1.,3.],[2.,4.]]


def test_api_blocks_path_escape_duplicate_and_foreign_origin():
    client=TestClient(create_app())
    response=client.post('/api/import',files=[('files',('../x.csv',b'bad','text/csv'))])
    assert response.status_code==400
    response=client.post('/api/import',files=[('files',('x.csv',b'bad','text/csv')),('files',('x.csv',b'bad','text/csv'))])
    assert response.json()['error']['code']=='duplicate_filename'
    response=client.post('/api/import',headers={'Origin':'https://hostile.example'},files=[('files',('x.csv',b'bad','text/csv'))])
    assert response.status_code==403


def test_api_zip_slip_rejected():
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as z: z.writestr('../x.csv','a,b\n1,2')
    client=TestClient(create_app())
    response=client.post('/api/import',files=[('files',('bundle.zip',buffer.getvalue(),'application/zip'))])
    assert response.status_code==400
    assert response.json()['error']['code']=='unsafe_path'


def test_api_does_not_serve_python_or_tests():
    client=TestClient(create_app())
    assert client.get('/').status_code==200
    assert client.get('/app.js').status_code==200
    assert client.get('/neuroscope/server.py').status_code==404
    assert client.get('/pyproject.toml').status_code==404


def test_exact_origin_allowlist():
    with pytest.raises(ValueError): create_app(allow_origins=['*'])
    client=TestClient(create_app(allow_origins=['https://joshua-k-johnson.github.io']))
    response=client.options('/api/import',headers={'Origin':'https://joshua-k-johnson.github.io','Access-Control-Request-Method':'POST'})
    assert response.headers.get('access-control-allow-origin')=='https://joshua-k-johnson.github.io'
