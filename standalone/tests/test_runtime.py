# Copyright IBM Corp. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

ROOT=Path(__file__).resolve().parents[2]
ENV=ROOT/'.env.standalone.local'

class Profiles(unittest.TestCase):
    def test_preserved_saas_files(self):
        from hashlib import sha256
        manifest=json.loads((ROOT/'standalone/tests/baseline-sha256.json').read_text())
        for name,digest in manifest.items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),digest,name)

    def test_saas_original_imports(self):
        env=dict(os.environ); env.pop('IAI_DEPLOYMENT',None)
        r=subprocess.run([sys.executable,'-c','import app, verify_oauth, config; assert config.deployment == "saas"; assert app.token_exchange is verify_oauth.token_exchange; assert app.get_actor_token is verify_oauth.get_actor_token'],cwd=ROOT,env=env,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)

    def test_rc2_readback_and_case_compatibility(self):
        from standalone.prepare import read_scopes, same_rule_source
        allowed={'course.read','course.enroll'}
        self.assertEqual(read_scopes({'scope':'course.read course.enroll'}),allowed)
        self.assertEqual(read_scopes({'scopes':['course.enroll','course.read']}),allowed)
        self.assertEqual(read_scopes({'scope':'course.read course.enroll','scopes':list(allowed)}),allowed)
        with self.assertRaises(RuntimeError): read_scopes({'scope':'course.read','scopes':['course.enroll']})
        def rule(uid,label,body='outputData.decision="deny";'):
            return 'var expected = '+json.dumps({'users':{uid:label},'agent':'agent'})+';\n'+body
        self.assertTrue(same_rule_source(rule('human','Scott'),rule('human','scott')))
        self.assertFalse(same_rule_source(rule('human','Scott'),rule('HUMAN','scott')))
        self.assertFalse(same_rule_source(rule('human','Scott'),rule('human','rick')))
        self.assertFalse(same_rule_source(rule('human','Scott'),rule('human','scott','outputData.decision="allow";')))

    def test_invalid_profile_fails(self):
        r=subprocess.run([sys.executable,'-c','import config'],cwd=ROOT,env={**os.environ,'IAI_DEPLOYMENT':'typo'},capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)

    def test_standalone_mocked_runtime(self):
        # Never modify the customer's real configuration. Use a temporary repository copy.
        import shutil
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            for p in ROOT.glob('*.py'): shutil.copy(p,d/p.name)
            for name in ('.env.example','.env.standalone.example','templates','standalone'):
                p=ROOT/name
                if p.is_dir(): shutil.copytree(p,d/name,ignore=shutil.ignore_patterns('__pycache__'))
                else: shutil.copy(p,d/name)
            import ssl
            ca=ssl.get_default_verify_paths().cafile
            self.assertTrue(ca)
            values={'VERIFY_ISSUER':'https://verify.example/oauth2','VERIFY_AUTHORIZATION_ENDPOINT':'https://verify.example/oauth2/authorize','VERIFY_TOKEN_ENDPOINT':'https://verify.example/oauth2/token','VERIFY_JWKS_URI':'https://verify.example/oauth2/jwks','SUBJECT_CLIENT_ID':'subject','SUBJECT_CLIENT_SECRET':'secret','SUBJECT_REDIRECT_URI':'http://localhost:8000/callback','SUBJECT_SCOPES':'openid profile email course.read course.enroll','APP_BASE_URL':'http://localhost:8000','AGENT_ID':'agent','ACTOR_CLIENT_ID':'identity-agent','ACTOR_CLIENT_SECRET':'secret-actor','STS_CLIENT_ID':'task-agent','STS_CLIENT_SECRET':'secret-task','VERIFY_MANAGEMENT_CLIENT_ID':'read','VERIFY_MANAGEMENT_CLIENT_SECRET':'read-secret','IAI_ISSUER':'https://iai.example/oauth2','IAI_TOKEN_ENDPOINT':'https://iai.example/oauth2/token','IAI_JWKS_URI':'https://iai.example/oauth2/jwks','IAI_INTROSPECTION_ENDPOINT':'https://iai.example/oauth2/introspect','IAI_CA_CERT':ca,'IAI_SUBJECT_TOKEN_TYPE':'urn:ibm:verify:human-jwt','IAI_ALLOWED_USERS_JSON':'{"human":"scott"}','SESSION_SECRET':'s'*40,'AGENT_ADT_TYPE':'urn:ibm:demo:verify:agent_action','COURSE_API_AUDIENCE':'course-api'}
            (d/ENV.name).write_text('\n'.join(f"{k}='{v}'" for k,v in values.items()))
            (d/'.env').write_text('VERIFY_ISSUER=https://wrong.example/oauth2\nGEMINI_API_KEY=wrong\nUSE_LLM=true\n')
            env={**os.environ,'IAI_DEPLOYMENT':'standalone','VERIFY_TOKEN_ENDPOINT':'https://wrong.example/token','GEMINI_API_KEY':'wrong','USE_LLM':'true'}
            r=subprocess.run([sys.executable,'-c',MOCK_SCRIPT],cwd=d,env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stdout+'\n'+r.stderr)

MOCK_SCRIPT = r'''
import asyncio, os, time
from unittest.mock import patch, AsyncMock
from cryptography.hazmat.primitives.asymmetric import rsa
from types import SimpleNamespace
import jwt
import app
from config import settings, deployment
from standalone import oauth
from rar_builder import build_agent_authorization_details
assert deployment=='standalone' and app.token_exchange is oauth.token_exchange
assert settings.token_endpoint=='https://verify.example/oauth2/token' and not settings.use_llm and not settings.gemini_api_key
assert oauth.build_login_url.__module__=='verify_oauth'
key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
keys=SimpleNamespace(get_signing_key_from_jwt=lambda t:SimpleNamespace(key=key.public_key()))
ids={'sub':'human','preferred_username':'Scott'}
assert oauth.canonical_username('human','Scott')=='scott'
assert oauth.canonical_username('human','SCOTT')=='scott'
for uid,label in [('other','Scott'),('human','Rick'),('human','scott@example.com')]:
    try: oauth.canonical_username(uid,label); raise AssertionError('unapproved identity accepted')
    except PermissionError: pass
rar=[build_agent_authorization_details('identity-agent','scott','list_available_courses','course-api','courses','ALL','scott')]
claims={'iss':oauth.ISSUER,'sub':'human','exp':int(time.time())+300,'aud':['course-api','task-agent'],'client_id':'task-agent','act':{'sub':'agent'},'scope':'course.read','authorization_details':rar}
encoded=jwt.encode(claims,key,algorithm='RS256')
assert oauth.verified_jwt(encoded,keys,oauth.ISSUER,'course-api')['sub']=='human'
try: oauth.verified_jwt(encoded,keys,oauth.ISSUER,'different'); raise AssertionError('bad audience accepted')
except jwt.InvalidAudienceError: pass
async def main():
  with patch.object(oauth,'post_iai',AsyncMock(return_value={'access_token':'delegated'})) as post:
    await oauth.token_exchange('human','actor',rar)
    endpoint,cid,secret,data=post.call_args.args
    assert endpoint=='https://iai.example/oauth2/token' and cid=='task-agent' and data['scope']=='course.read' and data['subject_token_type']=='urn:ibm:verify:human-jwt'
  with patch.object(oauth,'IAI_KEYS',keys), patch.object(oauth,'post_iai',AsyncMock(return_value={**claims,'active':True})):
    result=await oauth.call_verified_course_api(encoded,'list_available_courses','scott','scott',ids,rar)
    assert result['allowed']
    cross=await oauth.call_verified_course_api(encoded,'list_available_courses','rick','scott',ids,rar)
    assert not cross['allowed']
  with patch.object(oauth,'IAI_KEYS',keys), patch.object(oauth,'post_iai',AsyncMock(return_value={**claims,'active':False})):
    try: await oauth.call_verified_course_api(encoded,'list_available_courses','scott','scott',ids,rar); raise AssertionError('inactive token accepted')
    except PermissionError: pass
  for changed in ({'scope':'course.read course.enroll'},{'sub':'wrong'},{'act':{'sub':'wrong'}},{'client_id':'wrong'},{'authorization_details':[]},{'iss':'wrong'}):
    try: oauth.check_delegated({**claims,**changed},'list_available_courses',ids,rar); raise AssertionError('bad claim accepted')
    except PermissionError: pass
meta_rar=[{**rar[0], 'approvalMode':'auto_grant','required':True,'___id___':'runtime'}]
assert oauth.exact_details(meta_rar)==rar
for extra in ({'approvalMode':'on_request'},{'required':'true'},{'unknown':1}):
    try: oauth.check_delegated({**claims,'authorization_details':[{**rar[0],**extra}]},'list_available_courses',ids,rar); raise AssertionError('bad metadata accepted')
    except PermissionError: pass
asyncio.run(main())
'''

if __name__=='__main__': unittest.main()
