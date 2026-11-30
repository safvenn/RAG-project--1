"""Verify authenticated HTTPS and optionally migrate original PDFs; prints status only."""
import base64, json, pathlib, sys, urllib.request, urllib.error, uuid
url=sys.argv[1].rstrip('/')
access=json.loads(pathlib.Path('.deployment/access.json').read_text())
auth='Basic '+base64.b64encode((access['username']+':'+access['password']).encode()).decode()
def request(path, data=None, headers=None, method=None):
    h={'Authorization':auth}; h.update(headers or {})
    req=urllib.request.Request(url+path,data=data,headers=h,method=method)
    with urllib.request.urlopen(req,timeout=180) as r:
        return r.status,r.read()
for path in ['/healthz','/','/app/app.js','/file/show']:
    status,body=request(path)
    print(path,status,len(body))
try:
    urllib.request.urlopen(url+'/',timeout=30)
    raise RuntimeError('Anonymous access unexpectedly succeeded')
except urllib.error.HTTPError as e:
    assert e.code==401, e.code
    print('Anonymous access blocked: 401')
if '--persist' in sys.argv:
    existing=json.loads(request('/file/show')[1])['files']
    for p in pathlib.Path('uploads').rglob('*.pdf'):
        assert p.name in existing, 'Uploaded PDF did not persist'
    print('Persistent uploaded documents verified')
if '--migrate' in sys.argv or '--persist' in sys.argv:
    existing=json.loads(request('/file/show')[1])['files']
    for p in pathlib.Path('uploads').rglob('*.pdf'):
        if p.name in existing or '--persist' in sys.argv: continue
        boundary=uuid.uuid4().hex
        body=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{p.name}"\r\nContent-Type: application/pdf\r\n\r\n').encode()+p.read_bytes()+f'\r\n--{boundary}--\r\n'.encode()
        status,result=request('/file/upload',body,{'Content-Type':'multipart/form-data; boundary='+boundary})
        print('Document migration',status)
    status,body=request('/chat/?prompt=Summarize%20the%20uploaded%20document%20briefly.',b'',method='POST')
    assert status==200
    result=json.loads(body)
    print('RAG chat',status,'response fields',list(result))
    if isinstance(result.get('data'),dict):
        assert result['data'].get('Ai'), 'Empty AI response'
    assert not result.get('error'), 'Chat returned an error'
