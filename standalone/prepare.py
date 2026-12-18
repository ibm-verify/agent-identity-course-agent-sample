# Copyright IBM Corp. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
"""Provision only UC1-specific resources; never replace existing objects or provider settings."""
import argparse
import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote
import httpx
from standalone.environment import ROOT, load_environment, allowed_users

EXCHANGE = 'urn:ietf:params:oauth:grant-type:token-exchange'
ACCESS = 'urn:ietf:params:oauth:token-type:access_token'

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def cli(*args):
    p = subprocess.run(['ibm-agentid', *args], capture_output=True, text=True, check=True)
    return json.loads(p.stdout)

def create_cli(kind, data, directory):
    p = directory / (kind + '.json')
    p.write_text(json.dumps(data), encoding='utf-8')
    p.chmod(0o600)
    try:
        return cli('create', kind, '-d', str(p), '-o', 'json')
    finally:
        p.unlink(missing_ok=True)

def scope_values(value):
    if isinstance(value, str):
        return set(value.split())
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return set(value)
    raise RuntimeError('Invalid scope/audience representation')


def read_scopes(obj):
    values = [scope_values(obj[k]) for k in ('scope', 'scopes') if obj.get(k) is not None]
    require(not values or all(v == values[0] for v in values), 'Conflicting scope and scopes read-back')
    return values[0] if values else set()


def same_users(a, b):
    if not isinstance(a, dict) or a.keys() != b.keys():
        return False
    return all(isinstance(a[k], str) and (a[k] == b[k] or
               (a[k].isascii() and b[k].isascii() and a[k].lower() == b[k].lower())) for k in b)


def same_rule_source(actual, desired):
    # Allow only case variants of configured usernames; IDs, other configuration and code must match.
    if actual == desired:
        return True
    try:
        x, body_x = actual.split(';\n', 1)
        y, body_y = desired.split(';\n', 1)
        if not x.startswith('var expected = ') or not y.startswith('var expected = '):
            return False
        a, b = json.loads(x[len('var expected = '):]), json.loads(y[len('var expected = '):])
        return body_x == body_y and same_users(a.pop('users'), b.pop('users')) and a == b
    except (AttributeError, ValueError, KeyError, TypeError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Create missing UC1 objects after verification')
    args = parser.parse_args()
    os.umask(0o077)
    load_environment()
    e = os.environ
    users = allowed_users()
    base = e['IAI_ISSUER'].rstrip('/').removesuffix('/oauth2')
    require(e.get('IAI', '').rstrip('/') == base, 'IAI CLI connection must match standalone issuer')
    require(e['ACTOR_CLIENT_ID'] == 'identity-' + e['AGENT_ID'] and e['STS_CLIENT_ID'] == 'task-' + e['AGENT_ID'], 'Use dedicated identity- and task-<AgentID> clients')
    require(e['ACTOR_CLIENT_SECRET'] != e['STS_CLIENT_SECRET'], 'Use distinct client secrets')
    require(all(len(e[k]) >= 32 for k in ('ACTOR_CLIENT_SECRET','STS_CLIENT_SECRET')), 'Generate separate random client secrets')
    require(e.get('IAI_CONTEXT') and e.get('IAI_LOGIN_FILE'), 'Source CLI connection.env first')
    for key in ('IBM_AGENTID_SERVER', 'IBM_AGENTID_TOKEN', 'IBM_AGENTID_CONTEXT'):
        e.pop(key, None)
    subprocess.run(['ibm-agentid','login','-d',e['IAI_LOGIN_FILE'],'--context',e['IAI_CONTEXT']], check=True)
    subprocess.run(['ibm-agentid','context','use',e['IAI_CONTEXT']], check=True)
    admin = subprocess.check_output(['ibm-agentid','login','-d',e['IAI_LOGIN_FILE'],'--no-save','--print-token'], text=True).strip()
    require(bool(admin), 'No admin token')
    import ssl
    tls = ssl.create_default_context(cafile=os.path.expanduser(e['IAI_CA_CERT']))
    with httpx.Client(verify=tls, timeout=30, headers={'Authorization':'Bearer '+admin}) as mgmt, httpx.Client(verify=tls, timeout=30) as iaid, httpx.Client(timeout=30) as human:
        def get(path):
            r=mgmt.get(base+'/v1.0/'+path); r.raise_for_status(); return r.json()
        def post(path,data):
            r=mgmt.post(base+'/v1.0/'+path,json=data)
            require(r.status_code==201, f'Create {path} failed: HTTP {r.status_code}; inspect management logs')
        def discovery(client, prefix, mapping):
            issuer=e[prefix+'_ISSUER'].rstrip('/')
            r=client.get(issuer+'/.well-known/openid-configuration'); r.raise_for_status(); d=r.json()
            require(d.get('issuer')==issuer, f'{prefix} issuer mismatch')
            for field,key in mapping.items(): require(d.get(field)==e[key], f'{prefix} discovery mismatch: {field}')
            return d
        discovery(human,'VERIFY',{'authorization_endpoint':'VERIFY_AUTHORIZATION_ENDPOINT','token_endpoint':'VERIFY_TOKEN_ENDPOINT','jwks_uri':'VERIFY_JWKS_URI'})
        discovery(iaid,'IAI',{'token_endpoint':'IAI_TOKEN_ENDPOINT','jwks_uri':'IAI_JWKS_URI','introspection_endpoint':'IAI_INTROSPECTION_ENDPOINT'})
        a=cli('get','agents',e['AGENT_ID'],'-o','json')
        require(a.get('status')=='ACTIVE' and a.get('id')==e['AGENT_ID'], 'UC1 agent is not ACTIVE')
        require(any(o.get('value') in users and o.get('type')=='User' for o in a.get('owners',[])), 'Agent must have an approved SCIM user owner')
        p=get('oauth_providers/default')['token_settings']
        require(p.get('access_token_type')=='jwt' and p.get('signing_algorithm')=='RS256' and p.get('signing_key_store') and p.get('signing_key_label') and {'client_credentials',EXCHANGE}.issubset(p.get('grant_types',[])), 'Provider signing or grants not ready')
        keys=iaid.get(e['IAI_JWKS_URI']); keys.raise_for_status()
        require(any(k.get('kid')==p['signing_key_label'] for k in keys.json().get('keys',[])), 'Provider signing key missing from JWKS')
        reg=get('config/registry')['ownerValidation']; conn=p.get('user_registry_connection')
        require(conn and reg.get('enforcement')=='strict' and reg.get('serverConnection')==conn and reg.get('searchType')=='get_users', 'Registry/provider directory connection not ready')
        c=cli('get','server-connections','--name',conn,'-o','json')['http']
        require(c.get('base_url','').rstrip('/')==e['VERIFY_ISSUER'].rstrip('/').removesuffix('/oauth2') and all(c.get('searches',{}).get(k,{}).get('path')=='/v2.0/Users/{value}' and c['searches'][k].get('method')=='GET' for k in ('get_users','user_by_id')), 'Directory searches or Verify tenant mismatch')
        if p.get('pre_mapping_rule_id') or p.get('post_mapping_rule_id') or p.get('enrich_request_rule_id') or p.get('token_access_policy_id'):
            print('NOTICE: shared provider rules exist; inspect their effects. No provider settings will be changed.')
        # Verify each approved human is active and mapped to the intended exact identity.
        res=human.post(e['VERIFY_TOKEN_ENDPOINT'],data={'grant_type':'client_credentials','client_id':e['VERIFY_MANAGEMENT_CLIENT_ID'],'client_secret':e['VERIFY_MANAGEMENT_CLIENT_SECRET'],**({'scope':e['VERIFY_MANAGEMENT_SCOPES']} if e.get('VERIFY_MANAGEMENT_SCOPES') else {})}); res.raise_for_status()
        token=res.json()['access_token']
        for uid,label in users.items():
            u=human.get(c['base_url'].rstrip('/')+'/v2.0/Users/'+quote(uid,safe=''),headers={'Authorization':'Bearer '+token}); u.raise_for_status(); u=u.json()
            require(u.get('id')==uid and u.get('active') is True, 'Approved human is not an active SCIM user')
        print('PASS: discovery, signing, grants, directory and agent readiness')
        adt=e['AGENT_ADT_TYPE']; actor=e['ACTOR_CLIENT_ID']; task=e['STS_CLIENT_ID']; ag=e['AGENT_ID']; typ=e['IAI_SUBJECT_TOKEN_TYPE']
        schema=json.loads((ROOT/'payloads/agent_action_adt_registration.json').read_text())['schema']
        expected={'users':users,'agent':ag,'humanIssuer':e['VERIFY_ISSUER'].rstrip('/'),'humanClient':e['SUBJECT_CLIENT_ID'],'iaiIssuer':e['IAI_ISSUER'].rstrip('/'),'actorClient':actor,'taskClient':task,'grant':EXCHANGE,'adt':adt,'audience':'course-api'}
        rule_names={'enrichment':'uc1-enrich-'+ag,'access':'uc1-access-'+ag}
        rule_sources={k:'var expected = '+json.dumps(expected,separators=(',',':'))+';\n'+(ROOT/'standalone/policies/common.js').read_text()+'\n'+(ROOT/f'standalone/policies/{k}.js').read_text() for k in rule_names}
        actor_config={'client_id':actor,'client_secret':e['ACTOR_CLIENT_SECRET'],'client_name':'UC1 Identity client','grant_types':['client_credentials'],'token_endpoint_auth_method':'client_secret_basic','enabled':True,'extension':{'entity_id':ag,'entity_type':'agent'}}
        task_config={'client_id':task,'client_secret':e['STS_CLIENT_SECRET'],'client_name':'UC1 Task client','grant_types':[EXCHANGE],'authorization_details_types':[adt],'token_endpoint_auth_method':'client_secret_basic','enabled':True,'audience':['course-api'],'scopes':['course.read','course.enroll'],'extension':{'entity_id':ag,'entity_type':'agent','subject_token_types':[typ],'actor_token_types':[ACCESS],'requested_token_types':[ACCESS],'actor_token_required':True,'skip_default_may_act_validation':False,'restrict_scopes':True,'restrict_authorization_details_types':True,'ignore_unknown_authorization_details_types':False,'authorization_details_type_filters':[{'type':adt,'option':'none'}],'enrich_request_rule_id':rule_names['enrichment'],'token_access_policy_id':rule_names['access']}}
        def find(items,key,value):
            matches=[x for x in items if x.get(key)==value]; require(len(matches)<=1,'Duplicate '+value); return matches[0] if matches else None
        def match_type(t):
            require(t.get('issuer')==expected['humanIssuer'] and t.get('validate',{}).get('jwksUri')==e['VERIFY_JWKS_URI'] and t.get('validate',{}).get('allowedSigningAlgs')==['RS256'] and all(t.get('identityMapping',{}).get(k)==v for k,v in {'entityType':'user','searchBy':'id','subjectId':'sub'}.items()),'Existing external JWT type is incompatible')
        def match_adt(t): require(json.loads(t['schema'])==json.loads(schema) and t.get('type')==adt,'Existing UC1 ADT schema is incompatible')
        def match_rule(t,k): require(same_rule_source(t.get('source'),rule_sources[k]) and t.get('class')==('mappingrule' if k=='enrichment' else 'accesspolicy'),'Existing UC1 rule differs; do not overwrite')
        def match_client(t, cfg):
            for k in ('client_id','enabled','token_endpoint_auth_method','grant_types'):
                require(t.get(k)==cfg[k],f'{cfg["client_id"]}: incompatible {k}')
            ext=t.get('extension',{})
            for k,v in cfg['extension'].items():
                require(ext.get(k)==v,f'{cfg["client_id"]}: missing or incompatible extension {k}')
            for k in ('audience','authorization_details_types'):
                if k in cfg: require(scope_values(t.get(k) or [])==set(cfg[k]),f'{cfg["client_id"]}: incompatible {k}')
            if 'scopes' in cfg: require(read_scopes(t)==set(cfg['scopes']), f'{cfg["client_id"]}: incompatible scopes')
        types=cli('get','custom-token-types','--search',typ,'-o','json'); t=find(types,'name',typ)
        if t: match_type(cli('get','custom-token-types',t['id'],'-o','json'))
        adts=cli('get','auth-detail-types','-o','json'); ad=find(adts,'type',adt)
        adt_id=base64.urlsafe_b64encode(adt.encode()).decode().rstrip('=')
        if ad: match_adt(cli('get','auth-detail-types',adt_id,'-o','json'))
        # GET by exact identifier; never infer absence from a paginated inventory.
        def optional(path):
            r=mgmt.get(base+'/v1.0/'+path)
            if r.status_code==404: return None
            r.raise_for_status(); return r.json()
        rules={k:optional('rules/'+n) for k,n in rule_names.items()}
        clients={cfg['client_id']:optional('oauth_clients/'+quote(cfg['client_id'],safe='')) for cfg in (actor_config,task_config)}
        for k,v in rules.items():
            if v: match_rule(v,k)
        for cfg in (actor_config,task_config):
            if clients[cfg['client_id']]: match_client(clients[cfg['client_id']],cfg)
        print('Plan:', 'reuse' if t else 'create', 'human trust;', 'reuse' if ad else 'create', 'ADT;', {k:'reuse' if v else 'create' for k,v in rules.items()}, {k:'reuse' if v else 'create' for k,v in clients.items()})
        if not args.apply:
            print('Dry run: no resources created. Run again with --apply after review.'); return
        with tempfile.TemporaryDirectory(prefix='uc1-') as td:
            td=Path(td)
            if not t:
                created=create_cli('custom-token-types',{'name':typ,'type':'urn:ietf:params:oauth:token-type:jwt','issuer':expected['humanIssuer'],'validate':{'jwksUri':e['VERIFY_JWKS_URI'],'allowedSigningAlgs':['RS256']},'identityMapping':{'entityType':'user','searchBy':'id','subjectId':'sub'}},td)
                match_type(cli('get','custom-token-types',created['id'],'-o','json'))
            if not ad:
                create_cli('auth-detail-types',{'type':adt,'description':'UC1 course authorization','schema':schema,'signatureStrategy':'full_hash'},td)
                match_adt(cli('get','auth-detail-types',adt_id,'-o','json'))
            for k,n in rule_names.items():
                if not rules[k]: create_cli('rules',{'name':n,'class':'mappingrule' if k=='enrichment' else 'accesspolicy','source':rule_sources[k]},td)
                match_rule(get('rules/'+n),k)
            for cfg in (actor_config,task_config):
                if not clients[cfg['client_id']]:
                    if cfg['client_id']==actor:
                        create_cli('clients',cfg,td)
                    else:
                        # Full Task extension and rule binding: retain management REST until CLI round-trip is verified.
                        post('oauth_clients',cfg)
                match_client(get('oauth_clients/'+quote(cfg['client_id'],safe='')),cfg)
        print('PASS: UC1 resource read-back. Validate runtime before publishing. Existing client secrets must be the original issued secrets.')

if __name__=='__main__':
    try: main()
    except Exception as exc:
        # No response bodies or credentials printed.
        raise SystemExit(f'UC1 provisioning stopped: {type(exc).__name__}: {exc}')
