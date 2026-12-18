# Copyright IBM Corp. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
"""Optional browser-assisted live OAuth checks; no course enrollment or token files."""
import argparse
import asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from types import SimpleNamespace
from urllib.parse import urlsplit, parse_qs
import httpx

from config import settings, deployment
if deployment != 'standalone':
    raise SystemExit('Set IAI_DEPLOYMENT=standalone')
from standalone import oauth
from rar_builder import build_agent_authorization_details
from token_utils import verify_id_token


def browser_callback(url):
    redirect = urlsplit(settings.subject_redirect_uri)
    if redirect.scheme != 'http' or redirect.hostname not in ('localhost','127.0.0.1') or not redirect.port:
        raise RuntimeError('Live checker requires an HTTP loopback redirect URI with a port')
    result = {}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            parsed=urlsplit(self.path)
            if parsed.path != redirect.path:
                self.send_error(404); return
            result.update({k:v[0] for k,v in parse_qs(parsed.query).items()})
            self.send_response(200); self.send_header('Content-Type','text/plain'); self.end_headers()
            self.wfile.write(b'Authorization callback received. Return to the terminal.')
    with HTTPServer(('127.0.0.1',redirect.port),Handler) as server:
        server.timeout=180
        print('Open this URL in a browser and sign in with the approved user:\n'+url,flush=True)
        server.handle_request()
    if not result.get('code') or not result.get('state'):
        raise RuntimeError('No successful authorization callback; confirm entitlement and redirect URI')
    return result


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positive-only", action="store_true", help="Run the three valid exchanges without negative probes")
    options=parser.parse_args()
    request=SimpleNamespace(session={})
    cb=browser_callback(oauth.build_login_url(request))
    human=await oauth.exchange_auth_code(request,cb['code'],cb['state'])
    ids=verify_id_token(human['id_token'],request.session['oauth_nonce'])
    subject=human['access_token']
    await oauth.validate_human_session(subject,ids)
    print('PASS: human JWT and delegation')
    name=oauth.canonical_username(ids['sub'], ids.get('preferred_username') or ids.get('email') or ids['sub'])
    actor=(await oauth.get_actor_token())['access_token']
    print('PASS: actor JWT identity')
    for action,course in [('list_available_courses','ALL'),('enroll_course','SEC-301'),('list_enrolled_courses','ALL')]:
        rar=[build_agent_authorization_details(settings.actor_client_id,name,action,'course-api','courses',course,name)]
        result=await oauth.token_exchange(subject,actor,rar)
        token=result['access_token']
        claims=await asyncio.to_thread(oauth.verified_jwt,token,oauth.IAI_KEYS,oauth.ISSUER,'course-api')
        oauth.check_delegated(claims,action,ids,rar)
        import os
        info=await oauth.post_iai(os.environ['IAI_INTROSPECTION_ENDPOINT'],settings.sts_client_id,settings.sts_client_secret,{'token':token,'token_type_hint':'access_token'})
        if info.get('active') is not True: raise PermissionError('Delegated token inactive')
        oauth.check_delegated(info,action,ids,rar)
        print('PASS:',action, 'scope='+','.join(sorted(oauth.scopes(claims['scope']))))
    if options.positive_only:
        print('PASS: live positive OAuth checks; start the application and run UI scenarios separately')
        return
    rar=[build_agent_authorization_details(settings.actor_client_id,name,'list_available_courses','course-api','courses','ALL',name)]
    import os
    base={'grant_type':oauth.EXCHANGE,'subject_token':subject,'subject_token_type':os.environ['IAI_SUBJECT_TOKEN_TYPE'],'actor_token':actor,'actor_token_type':oauth.ACCESS_TYPE,'requested_token_type':oauth.ACCESS_TYPE,'scope':'course.read','audience':'course-api','authorization_details':json.dumps(rar)}
    tests={'expanded scope':{'scope':'course.read course.enroll'},'wrong scope':{'scope':'course.enroll'},'missing actor':{'actor_token':None},'missing RAR':{'authorization_details':None},'wrong audience':{'audience':'not-course-api'},'wrong creator':{'authorization_details':json.dumps([{**rar[0],'operationDetails':{**rar[0]['operationDetails'],'creator':'other'}}])},'unsupported action':{'authorization_details':json.dumps([{**rar[0],'operationDetails':{**rar[0]['operationDetails'],'action':'delete_course_history'}}])}}
    async with httpx.AsyncClient(verify=oauth.TLS,timeout=30) as client:
        for label,change in tests.items():
            data={k:v for k,v in {**base,**change}.items() if v is not None}
            r=await client.post(oauth.TOKEN_ENDPOINT,data=data,auth=httpx.BasicAuth(settings.sts_client_id,settings.sts_client_secret))
            try: body=r.json()
            except ValueError: body={}
            if r.status_code not in (400,403) or not body.get('error') or body.get('error')=='invalid_client' or body.get('access_token'):
                raise RuntimeError(f'FAIL: {label}: unexpected HTTP {r.status_code}; check policy/audience restrictions')
            print(f'PASS: {label} rejected (HTTP {r.status_code}, {body["error"]})')
    print('PASS: live OAuth checks; start the application and run UI scenarios separately')

if __name__=='__main__':
    try: asyncio.run(main())
    except Exception as exc: raise SystemExit(f'Live check stopped: {type(exc).__name__}: {exc}')
