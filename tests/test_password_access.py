import base64,io
from unittest.mock import Mock
import pytest
import hosted_app

def call(app,path='/',password=None,username='household',method='GET',scheme='https',raw=None):
 env={'PATH_INFO':path,'REQUEST_METHOD':method,'wsgi.url_scheme':scheme,'wsgi.input':io.BytesIO(b'')}
 if password is not None:env['HTTP_AUTHORIZATION']='Basic '+base64.b64encode((username+':'+password).encode()).decode()
 if raw is not None:env['HTTP_AUTHORIZATION']=raw
 captured={}
 def start(status,headers,exc_info=None):captured.update(status=int(status.split()[0]),headers=dict(headers))
 captured['body']=b''.join(app(env,start));return captured
@pytest.fixture
def protected(monkeypatch):
 monkeypatch.setenv('DASHBOARD_PASSWORD','test-only-example-password-2026')
 def inner(e,s):s('200 OK',[('Content-Type','application/json')]);return [b'{"private":true}']
 mock=Mock(side_effect=inner);return hosted_app.password_protected(mock),mock
@pytest.mark.parametrize('path,method',[('/','GET'),('/index.html','GET'),('/app.js','GET'),('/import.html','GET'),('/demo-data.js','GET'),('/api/runs/latest','GET'),('/api/analyze','POST'),('/api/pdf','POST'),('/api/review','GET'),('/','HEAD'),('/data/local/battle.db','GET')])
def test_unauthenticated_blocked(protected,path,method):
 app,inner=protected;r=call(app,path,method=method);assert r['status']==401 and 'WWW-Authenticate' in r['headers'];assert b'private' not in r['body'];inner.assert_not_called()
def test_missing_password_fails_closed(protected,monkeypatch):
 app,inner=protected
 for pw in ['', 'short']:
  monkeypatch.setenv('DASHBOARD_PASSWORD',pw);assert call(app)['status']==503
 inner.assert_not_called()
def test_credentials(protected):
 app,inner=protected
 for raw in ['Basic !!!','Bearer token','Basic '+('A'*5000),'Basic /w==']:assert call(app,raw=raw)['status']==401
 assert call(app,password='wrong')['status']==401
 assert call(app,password='test-only-example-password-2026',username='other')['status']==401
 assert call(app,password='test-only-example-password-2026')['status']==200
 assert inner.call_count==1
def test_https(protected):
 app,inner=protected;assert call(app,password='test-only-example-password-2026',scheme='http')['status']==403;inner.assert_not_called()
def test_attempt_limit(protected):
 app,inner=protected
 for _ in range(10):assert call(app,password='wrong')['status']==401
 r=call(app,password='wrong');assert r['status']==429 and r['headers']['Retry-After']=='60';inner.assert_not_called()
def test_health_no_private_data(protected,monkeypatch):
 app,inner=protected;monkeypatch.delenv('DASHBOARD_PASSWORD');r=call(app,'/api/health');assert r['status']==200 and r['body']==b'ready';inner.assert_not_called()
def test_rotation_and_headers(protected,monkeypatch):
 app,inner=protected;r=call(app,password='test-only-example-password-2026');assert r['headers']['Cache-Control']=='no-store';assert r['headers']['X-Robots-Tag']=='noindex, nofollow'
 monkeypatch.setenv('DASHBOARD_PASSWORD','a-different-test-password');assert call(app,password='test-only-example-password-2026')['status']==401;assert call(app,password='a-different-test-password')['status']==200
