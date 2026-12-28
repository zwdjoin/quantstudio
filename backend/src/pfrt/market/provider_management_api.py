"""Authenticated routes installed inside the existing API boundary."""
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


def install(app, manager, work):
    def invoke(fn):
        try:
            return fn()
        except KeyError:
            raise HTTPException(404, 'PROVIDER_NOT_FOUND') from None
        except FileExistsError:
            raise HTTPException(409, 'PROVIDER_REVISION_CONFLICT') from None
        except PermissionError:
            raise HTTPException(403, 'PROVIDER_NOT_READY') from None
        except (ValueError, TypeError):
            raise HTTPException(422, 'PROVIDER_CONFIG_INVALID') from None

    async def body(request, keys):
        # Never echo request values, including accidentally supplied credentials.
        raw = await request.body()
        if len(raw) > 8192:
            raise HTTPException(413, 'PROVIDER_CONFIG_TOO_LARGE')
        import json
        try:
            value = json.loads(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(422, 'PROVIDER_CONFIG_INVALID') from None
        if not isinstance(value, dict) or set(value) != keys:
            raise HTTPException(422, 'PROVIDER_CONFIG_INVALID')
        return value

    async def call(fn):
        return JSONResponse(await work(lambda: invoke(fn)), headers={'Cache-Control':'no-store'})

    prefix = '/api/v1/data-center/provider-management'

    @app.get(prefix)
    async def providers():
        return await call(lambda: {'items': manager.list()})

    @app.get(prefix + '/{source}')
    async def detail(source: str):
        return await call(lambda: manager.detail(source))

    @app.post(prefix + '/{source}/register')
    async def register(source: str, request: Request):
        value = await body(request, {'configuration'})
        return await call(lambda: manager.register(source, value['configuration']))

    @app.put(prefix + '/{source}/configuration')
    async def configure(source: str, request: Request):
        value = await body(request, {'configuration', 'expected_revision'})
        return await call(lambda: manager.update(source, value['configuration'], value['expected_revision']))

    @app.put(prefix + '/{source}/enabled')
    async def enabled(source: str, request: Request):
        value = await body(request, {'enabled'})
        return await call(lambda: manager.set_enabled(source, value['enabled']))

    @app.get(prefix + '/{source}/capabilities')
    async def capabilities(source: str):
        return await call(lambda: manager.capabilities(source))

    @app.get(prefix + '/{source}/health')
    async def last_health(source: str):
        return await call(lambda: {'id':source, 'last_check':manager.detail(source)['last_check']})

    @app.post(prefix + '/{source}/health')
    async def health(source: str):
        return await call(lambda: manager.health(source))

    @app.get(prefix + '/{source}/history')
    async def history(source: str):
        return await call(lambda: {'items':manager.history(source)})

    @app.get(prefix + '/{source}/versions')
    async def versions(source: str):
        return await call(lambda: {'items':manager.versions(source)})
