import base64
import hmac
import os
from starlette.responses import Response, JSONResponse
from app.main import app

@app.middleware('http')
async def protect(request, call_next):
    if request.url.path == '/healthz':
        ready = getattr(request.app.state, 'vector_store', None) is not None
        return JSONResponse({'ready': ready}, status_code=200 if ready else 503)
    if not hmac.compare_digest(request.headers.get('x-origin-token', ''), os.environ['ORIGIN_TOKEN']):
        return Response(status_code=403)
    expected = 'Basic ' + base64.b64encode(('admin:' + os.environ['APP_PASSWORD']).encode()).decode()
    if not hmac.compare_digest(request.headers.get('authorization', ''), expected):
        return Response(status_code=401, headers={'WWW-Authenticate': 'Basic realm="Private RAG"'})
    if int(request.headers.get('content-length', '0')) > 20 * 1024 * 1024:
        return Response('Maximum upload size is 20 MB', status_code=413)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
