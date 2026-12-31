"""Exercise the assembled application without sharing its import-time database."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


class HttpBoundaryTests(unittest.TestCase):
    def run_app_check(self, code):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / "web" / "dist"
            (dist / "assets").mkdir(parents=True)
            (dist / "index.html").write_text("AUDIT_INDEX", encoding="utf-8")
            (dist / "favicon.txt").write_text("PUBLIC_ASSET", encoding="utf-8")
            (root / "private.txt").write_text("PRIVATE_CANARY", encoding="utf-8")
            env = {**os.environ, "MCPANEL_DATA_DIR": str(root / "data"),
                   "MCPANEL_WEB_DIST": str(dist),
                   "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
            result = subprocess.run(
                [sys.executable, "-c", textwrap.dedent("""
                    from fastapi.testclient import TestClient
                    from app.main import app
                    from app.database import engine
                    client = TestClient(app, raise_server_exceptions=False)
                """) + textwrap.dedent(code) + "\nclient.close()\nengine.dispose()\n"],
                env=env, capture_output=True, text=True, encoding="utf-8", timeout=45,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_spa_and_assets_cannot_escape_public_directory(self):
        self.run_app_check("""
            assert client.get('/').text == 'AUDIT_INDEX'
            assert client.get('/servers/42').text == 'AUDIT_INDEX'
            assert client.get('/favicon.txt').text == 'PUBLIC_ASSET'
            assert client.get('/api/not-a-route').status_code == 404
            for path in ['/%2e%2e/%2e%2e/private.txt',
                         '/..%2f..%2fprivate.txt', '/..%5c..%5cprivate.txt']:
                response = client.get(path)
                assert 'PRIVATE_CANARY' not in response.text, path
                if '%5c' not in path or __import__('os').name == 'nt':
                    assert response.status_code == 404, (path, response.text)
            # A symlink inside dist must not turn an external file into a public asset.
            import os
            from pathlib import Path
            dist = Path(os.environ['MCPANEL_WEB_DIST'])
            try:
                (dist / 'external.txt').symlink_to(dist.parent.parent / 'private.txt')
            except OSError:
                pass  # Windows may not grant the test account symlink privileges.
            else:
                assert client.get('/external.txt').status_code == 404
        """)

    def test_custom_validation_returns_422_without_echoing_input(self):
        self.run_app_check("""
            from types import SimpleNamespace
            from app.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role='owner')
            body = {'kind': 'package', 'name': 'test.zip', 'size': 0,
                    'options': {'name': 'test', 'port': 25565,
                                'min_memory': '4G', 'max_memory': '1G'}}
            response = client.post('/api/uploads', json=body)
            assert response.status_code == 422, response.text
            errors = response.json()['detail']
            assert errors and errors[0]['loc'] == ['body', 'options'], errors
            assert all('input' not in error and 'ctx' not in error for error in errors)
            body['options']['max_memory'] = '4G'
            assert client.post('/api/uploads', json=body).status_code == 201
        """)

    def test_admin_api_key_lifecycle_permissions_and_crud(self):
        self.run_app_check("""
            from app.database import SessionLocal, init_db
            from app.models import User
            from app.security import api_key_digest
            key_path = '/api/admin-api/key'
            credentials = dict(username='owner', password='original')
            def login(path, body):
                token = client.post('/api/auth/' + path, json=body).json()['token']
                return {'Authorization': 'Bearer ' + token}
            owner = login('setup', credentials)
            assert client.get(key_path, headers=owner).json()['enabled'] is False
            assert client.post(key_path).status_code == 401
            issued = client.post(key_path, headers=owner)
            assert 'no-store' in issued.headers['cache-control']
            key = issued.json()['key']
            h = {'X-API-Key': key}
            assert client.post(key_path, headers=owner).status_code == 409
            me = client.get('/api/auth/me', headers=h)
            assert me.json()['role'] == 'admin' and 'no-store' in me.headers['cache-control']
            assert client.get('/api/auth/me', headers=owner).json()['role'] == 'owner'
            assert client.get('/api/users', headers=h | owner).status_code == 401
            assert client.get('/api/users?token=' + key).status_code == 401
            assert client.get('/api/users', headers={'X-API-Key': key + 'x'}).status_code == 401
            for path in (key_path, '/api/users', '/api/settings', '/api/admin-api/docs', '/api/admin-api/docs.md'):
                data = client.get(path, headers=owner)
                assert data.status_code == 200 and key not in data.text and api_key_digest(key) not in data.text, path
            with SessionLocal() as db:
                issuer = db.get(User, 1)
                assert issuer.api_key_digest == api_key_digest(key)
                assert issuer.api_key_suffix == key[-6:]
            init_db()
            for method in ('GET','POST','DELETE'):
                assert client.request(method, key_path, headers=h).status_code == 403
            assert client.post('/api/auth/logout', headers=h).status_code == 403
            assert client.post('/api/users/1/transfer-owner', headers=h).status_code == 403
            assert client.post('/api/users', headers=h, json=dict(username='u', password='p',role='admin')).status_code == 403
            result = client.post('/api/groups', headers=h, json={'name':'room'}).json()
            path = '/api/groups/' + str(result['id'])
            assert client.patch(path, headers=h, json={'name':'renamed'}).json()['name'] == 'renamed'
            assert client.get('/api/groups',headers=h).json()[0]['name'] == 'renamed'
            assert client.delete(path,headers=h).json()['ok']
            assert client.get('/api/groups',headers=h).json() == []
            upload = client.post('/api/uploads',headers=h,json={'kind':'package','name':'test.zip','size':3})
            assert upload.status_code == 201, upload.text
            path = '/api/uploads/' + upload.json()['id']
            chunk = client.put(path + '/chunks?offset=0',headers=h,content=b'abc')
            assert chunk.status_code == 200 and chunk.json()['received'] == 3, chunk.text
            assert client.get(path,headers=owner).json()['received'] == 3
            assert client.delete(path,headers=h).json()['ok']
            assert client.post('/api/auth/logout', headers=owner).status_code == 200
            assert client.get('/api/groups', headers=h).status_code == 200
            owner = login('login', credentials)
            new = client.post(key_path + '?replace=true', headers=owner).json()['key']
            bearer = {'Authorization': 'Bearer ' + new}
            assert client.get('/api/users',headers=h).status_code == 401
            assert client.get('/api/users',headers=bearer).status_code == 200
            assert client.get('/api/auth/me',headers=owner).json()['role'] == 'owner'
            assert client.post('/api/auth/change-password',headers=owner,
                json=dict(old_password='original',new_password='changed')).status_code == 200
            assert client.get('/api/users',headers=bearer).status_code == 401
        """)

    def test_key_cannot_survive_demotion_password_reset_or_id_reuse(self):
        self.run_app_check("""
            def token(path, username):
                response = client.post('/api/auth/' + path, json=dict(username=username, password='p'))
                return {'Authorization': 'Bearer ' + response.json()['token']}
            owner = token('setup', 'owner')
            def create():
                return client.post('/api/users', headers=owner,
                    json=dict(username='member', password='p', role='admin')).json()['id']
            uid = create()
            member = token('login','member')
            path = '/api/users/' + str(uid)
            key_path = '/api/admin-api/key'
            def issue():
                return {'X-API-Key':client.post(key_path, headers=member).json()['key']}
            old = issue()
            assert client.patch(path,headers=owner,json={'role':'helper'}).status_code == 200
            for endpoint in (key_path, '/api/admin-api/docs', '/api/admin-api/docs.md'):
                assert client.get(endpoint, headers=member).status_code == 403
            assert client.post(key_path, headers=member).status_code == 403
            client.patch(path,headers=owner,json={'role':'admin'})
            assert client.get('/api/users',headers=old).status_code == 401
            old = issue()
            client.patch(path,headers=owner,json={'new_password':'p'})
            assert client.get('/api/users',headers=old).status_code == 401
            member = token('login','member')
            old = issue()
            client.delete(path,headers=owner)
            assert create() == uid
            assert client.get('/api/users',headers=old).status_code == 401
        """)

    def test_api_reference_covers_all_http_and_websocket_routes(self):
        self.run_app_check("""
            from concurrent.futures import ThreadPoolExecutor
            from fastapi import routing
            from threading import Barrier
            import re
            token = client.post('/api/auth/setup', json=dict(username='owner',password='p')).json()['token']
            barrier = Barrier(4)
            def issue(_):
                barrier.wait(timeout=5)
                return client.post('/api/admin-api/key', headers={'Authorization':'Bearer '+token})
            with ThreadPoolExecutor(4) as pool:
                issued = list(pool.map(issue, range(4)))
            assert sorted(r.status_code for r in issued) == [200, 409, 409, 409]
            key = next(r.json()['key'] for r in issued if r.status_code == 200)
            h = {'X-API-Key':key}
            assert client.get('/api/admin-api/docs').status_code == 401
            ops = client.get('/api/admin-api/docs', headers=h).json()['operations']
            by_route = {(o['method'],o['path']):o for o in ops}
            expected = {(method.upper(),path) for path,methods in app.openapi()['paths'].items()
                        if path.startswith('/api/') for method in methods}
            for ctx in getattr(routing, 'iter_route_contexts', iter)(app.routes):
                route = getattr(ctx, 'original_route', ctx)
                if isinstance(route, routing.APIWebSocketRoute):
                    expected.add(('WS', str(app.url_path_for(route.name, **{
                        key: '{'+key+'}' for key in route.param_convertors}))))
            assert len(ops) == len(by_route) and set(by_route) == expected, set(by_route) ^ expected
            assert by_route['WS','/api/chat/ws/{group_id}']['access'] == '支持密钥'
            assert by_route['POST','/api/users/{user_id}/transfer-owner']['access'] == '仅所有者'
            assert by_route['GET','/api/uploads/{uid}/download']['access'] == '下载票据'
            assert by_route['GET','/api/servers/{server_id}/files']['access'] == '支持密钥'
            assert by_route['PUT','/api/uploads/{uid}/chunks']['body'] == 'application/octet-stream'
            assert by_route['POST','/api/archives/upload']['body'] == 'multipart/form-data'
            assert 'layers[].block' in [p['name'] for p in by_route['POST','/api/tools/superflat/apply']['params']]
            md = client.get('/api/admin-api/docs.md', headers=h)
            assert md.headers['content-type'].startswith('text/markdown')
            assert 'mc-panel-api.md' in md.headers['content-disposition']
            headings = re.findall(r'^### `([A-Z]+) (/api/[^`]+)`', md.text, re.M)
            assert len(headings) == len(expected) and set(headings) == expected
            assert 'x-chunk-sha256' in md.text and 'MCPANEL_API_KEY' in md.text and key not in md.text
        """)

    def test_api_key_websockets_header_only_and_live_revocation(self):
        self.run_app_check("""
            from app.database import SessionLocal
            from app.models import Server, ServerGroup
            from starlette.websockets import WebSocketDisconnect
            with SessionLocal() as db:
                db.add(Server(id=1,name='test',dir_name='test',port=25565))
                db.add(ServerGroup(id=1,name='test'))
                db.commit()
            token = client.post('/api/auth/setup',json=dict(username='owner',password='p')).json()['token']
            owner = {'Authorization':'Bearer '+token}
            path = '/api/admin-api/key'
            for url in ('/api/servers/1/console','/api/chat/ws/1'):
                key = client.post(path,headers=owner).json()['key']
                headers = {'X-API-Key':key} if 'chat' in url else {'Authorization':'Bearer '+key}
                try:
                    with client.websocket_connect(url+'?token='+key):
                        raise AssertionError('API key accepted from URL')
                except WebSocketDisconnect as exc:
                    assert exc.code == 4401
                with client.websocket_connect(url,headers=headers) as ws:
                    assert not client.delete(path,headers=owner).json()['enabled']
                    assert ws.receive()['code'] == 4401
                assert client.get('/api/users',headers=headers).status_code == 401
        """)

    def test_revoked_sessions_close_existing_websockets_and_reject_reconnect(self):
        self.run_app_check("""
            from app.database import SessionLocal
            from app.models import Server, ServerGroup
            from starlette.websockets import WebSocketDisconnect
            with SessionLocal() as db:
                db.add(Server(id=1, name='test', dir_name='test', port=25565))
                db.add(ServerGroup(id=1, name='test'))
                db.commit()
            client.post('/api/auth/setup', json={'username': 'owner', 'password': 'original'})
            for endpoint in ['/api/chat/ws/1', '/api/servers/1/console']:
                token = client.post('/api/auth/login', json={
                    'username': 'owner', 'password': 'original'}).json()['token']
                url = endpoint + '?token=' + token
                with client.websocket_connect(url) as ws:
                    response = client.post('/api/auth/logout', headers={
                        'Authorization': 'Bearer ' + token})
                    assert response.status_code == 200, response.text
                    message = ws.receive()
                    assert message['type'] == 'websocket.close', message
                    assert message['code'] == 4401, message
                try:
                    with client.websocket_connect(url):
                        raise AssertionError('Revoked token accepted by ' + endpoint)
                except WebSocketDisconnect as exc:
                    assert exc.code == 4401, exc.code
        """)


if __name__ == "__main__":
    unittest.main()
