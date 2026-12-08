import base64,importlib.util,io,json,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from PIL import Image
import pytest
import google_streetview_gaussian

@pytest.fixture
def server(tmp_path):
    path=Path(google_streetview_gaussian.__file__).parent/'web/server.py';spec=importlib.util.spec_from_file_location('capture_server_test',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.ROOT=tmp_path;module.DOWNLOADS=tmp_path/'downloads';http=ThreadingHTTPServer(('127.0.0.1',0),module.Handler);module.PORT=http.server_port;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    yield module,f'http://127.0.0.1:{http.server_port}'
    http.shutdown();http.server_close();thread.join(timeout=5)

def png(size=(8,8)):
    stream=io.BytesIO();Image.new('RGB',size,(30,80,120)).save(stream,format='PNG');return base64.b64encode(stream.getvalue()).decode()

def post(url,data,origin=None):
    return urllib.request.urlopen(urllib.request.Request(url+'/api/save-pair',data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':origin or url}),timeout=5)

def test_both_pngs_saved_without_browser_multiple_download_permission(server):
    module,url=server;data=dict(prefix='capture_20250101T010203Z',gaussian=png(),streetview=png())
    with post(url,data) as response:result=json.load(response)
    assert len(result['saved'])==2
    for item in result['saved']:
        file=module.DOWNLOADS/item['name'];assert file.exists();assert Image.open(file).size==(8,8)
        with urllib.request.urlopen(url+item['url'],timeout=5) as response:assert response.read()==file.read_bytes()
    with post(url,data) as response:again=json.load(response)
    assert {x['name'] for x in result['saved']}.isdisjoint(x['name'] for x in again['saved'])

@pytest.mark.parametrize('patch,origin',[({'prefix':'../escape'},None),({'streetview':png((9,8))},None),({},'https://unrelated.example')])
def test_invalid_capture_requests_do_not_write_files(server,patch,origin):
    module,url=server;data=dict(prefix='capture_20250101T010203Z',gaussian=png(),streetview=png());data.update(patch)
    with pytest.raises(urllib.error.HTTPError) as error:post(url,data,origin)
    assert error.value.code in [400,403];assert not module.DOWNLOADS.exists()


def reference_fixture(module, *, date='2025-09', file='source.png'):
    import numpy as np
    # Hue sectors detect mirrored and incorrectly oriented exports.
    image=np.zeros((128,256,3),dtype=np.uint8)
    for i,color in enumerate([(255,0,0),(0,255,0),(0,0,255),(255,255,0)]):image[:,i*64:(i+1)*64]=color
    Image.fromarray(image).save(module.ROOT/'source.png')
    (module.ROOT/'manifest.json').write_text(json.dumps(dict(date='2025-09')))
    (module.ROOT/'panorama_index.json').write_text(json.dumps(dict(sources=[dict(id='source',date=date,file=file)])))


def export_request(url,body):
    return urllib.request.urlopen(urllib.request.Request(url+'/api/export-reference',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':url}),timeout=60)


def test_cube_button_saves_six_native_faces_and_reusable_calibration(server):
    from google_streetview_gaussian.panorama import cube_from_manifest
    import numpy as np
    module,url=server;reference_fixture(module)
    with export_request(url,dict(mode='cube',source_id='source',cube_size=1024)) as response:result=json.load(response)
    folder=Path(result['folder']);assert folder.parent==module.DOWNLOADS
    assert {f.name for f in folder.iterdir()}=={'front.png','right.png','back.png','left.png','up.png','down.png','manifest.json'}
    assert all(Image.open(p).size==(1024,1024) for p in folder.glob('*.png'))
    sampler,info=cube_from_manifest(folder/'manifest.json','source')
    rgb,valid,_=sampler.sample(np.array([[1.,0,1.],[-1.,0,1.],[1.,0,-1.],[-1.,0,-1.]]))
    np.testing.assert_array_equal(rgb,[[0,0,255],[0,255,0],[255,255,0],[255,0,0]])
    assert valid.all();assert info['pano_id']=='source'
    for item in result['saved']:
        with urllib.request.urlopen(url+item['url'],timeout=5) as response:assert response.read()==(folder/item['name']).read_bytes()


def test_panorama_button_respects_ratio_heading_and_reports_provenance(server):
    module,url=server;reference_fixture(module)
    with export_request(url,dict(mode='panorama',source_id='source',cube_size=1024,width=1920,aspect=2.5,hfov=180,bottom=20,yaw=45)) as response:result=json.load(response)
    folder=Path(result['folder'])
    with Image.open(folder/'panorama.png') as im:
        assert im.size==(1920,768);assert im.getpixel((960,384))==(0,0,255)
    info=json.loads((folder/'panorama.json').read_text())
    assert info['center_yaw_pano_degrees']==45;assert info['source_id']=='source';assert info['date']=='2025-09'
    assert info['generative_ai_used'] is False;assert info['inpainting_used'] is False
    assert 'source' not in info;assert len(info['source_sha256'])==64


@pytest.mark.parametrize('change',[
    dict(date='2025-08'),dict(file='../outside.png'),dict(body=dict(source_id='missing')),
    dict(body=dict(cube_size=100000)),dict(body=dict(aspect=float('nan'))),
])
def test_reference_export_rejects_wrong_month_unknown_source_and_invalid_settings(server,change):
    module,url=server;reference_fixture(module,**{k:v for k,v in change.items() if k!='body'})
    body=dict(mode='panorama',source_id='source',cube_size=1024);body.update(change.get('body',{}))
    with pytest.raises(urllib.error.HTTPError) as error:export_request(url,body)
    assert error.value.code==400;assert not module.DOWNLOADS.exists()
