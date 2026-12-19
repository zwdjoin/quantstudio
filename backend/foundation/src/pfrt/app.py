"""Loopback-only foundation service: health only, no business data access."""
from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse
from .contracts import Health,Error,Capabilities
from .platform import capabilities
from pfrt.preview import preview
from pathlib import Path
MAX_BODY = 65536
class Boundary:
    def __init__(self, app): self.app=app
    async def __call__(self, scope, receive, send):
        if scope['type']!='http':
            if scope['type']=='websocket': await send({'type':'websocket.close','code':1008})
            else: await self.app(scope,receive,send)
            return
        headers=dict(scope.get('headers',[]))
        if headers.get(b'origin') is not None:
            await JSONResponse(Error(code='ORIGIN_DENIED').model_dump(),403)(scope,receive,send);return
        length=headers.get(b'content-length',b'0')
        if not length.isdigit() or int(length)>MAX_BODY:
            await JSONResponse(Error(code='REQUEST_TOO_LARGE').model_dump(),413)(scope,receive,send);return
        messages=[];size=0
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            size+=len(message.get('body',b''))
            if size>MAX_BODY:
                await JSONResponse(Error(code='REQUEST_TOO_LARGE').model_dump(),413)(scope,receive,send);return
            messages.append(message)
            if not message.get('more_body',False):break
        async def replay(): return messages.pop(0) if messages else {'type':'http.disconnect'}
        await self.app(scope,replay,send)
def create_app():
    app=FastAPI(title='PFRT foundation',version='0.1.0.dev0',docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(Boundary)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','[::1]'])
    @app.get('/capabilities',response_model=Capabilities)
    def get_capabilities():return Capabilities(**capabilities(__import__('platform').system()).__dict__)
    @app.post('/preview')
    def preview_file(request: __import__('fastapi').Request, body: __import__('.contracts', fromlist=['PreviewRequest']).PreviewRequest):
        path=Path(body.path).resolve()
        if not path.is_file():
            return JSONResponse({'code':'FILE_REQUIRED'},status_code=422)
        try:
            with path.open('rb') as stream: result=preview(stream.read(65537),body.as_of)
            return result
        except (OSError,ValueError,TypeError) as error:
            code=str(error)
            if not code.replace('_','').isalnum(): code='INVALID_INPUT'
            return JSONResponse({'code':code},status_code=422)
    @app.get('/health',response_model=Health)
    def health():return Health()
    return app
