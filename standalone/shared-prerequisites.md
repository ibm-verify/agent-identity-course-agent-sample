# Prepare shared IAI prerequisites (only if missing)

Return to [UC1 setup](README.md) after these checks. If you completed onboarding or a standalone token-exchange task on this deployment, reuse its approved directory, provider and signing settings. Use these procedures only for missing prerequisites. Changes affect the shared IAI deployment, not just UC1; obtain administrator approval before applying them. Never replace existing secrets, keys, policy rules or incompatible settings with guessed values. Run each block in Bash from the private `UC1_WORK` directory established in the main guide; stop on unexpected output.

## Directory connection and owner policy

Set `DIRECTORY_URL`, `AGENT_OWNER`, `IAI_ADMIN_TOKEN` and the CLI context as in Step 2. Choose the existing approved connection name if available. Check the registry configuration (404 may indicate no configuration).

**A.1 — Inspect connection inventory and registry**

```bash
ibm-agentid get server-connections -o json | jq 'map({name,type})'
read -r -p 'Approved existing or new connection name: ' CONNECTION_NAME
export CONNECTION_NAME
REGISTRY_HTTP=$(curl -sS --cacert "$IAI_CA_CERT" -H "Authorization: Bearer $IAI_ADMIN_TOKEN" \
 "$IAI/v1.0/config/registry" -o registry-before.json -w '%{http_code}')
printf 'Registry HTTP %s\n' "$REGISTRY_HTTP"
if [ "$REGISTRY_HTTP" = 200 ]; then jq '.ownerValidation' registry-before.json; fi
```

**Expected:** existing connection and owner policy, or an approved new setup. Only treat 404 as unset if the response is `CSINH2001E` / `Registry configuration not found.` or `not_found` / `registry configuration has not been set`. Stop on any other response.

**Skip A.2 if the approved connection exists; verify it in A.3.** Create a connection only if absent. The credential must be the original approved Verify API client with user-read access. The existing connection may already include both searches.

**A.2 — Create missing directory connection**

```bash
read -r -p 'Directory client ID: ' DIRECTORY_CLIENT_ID
read -rs -p 'Directory client secret: ' DIRECTORY_CLIENT_SECRET; printf '\n'
ibm-agentid get server-connections -o json > connections.json &&
jq -e --arg n "$CONNECTION_NAME" 'type=="array" and all(.[];.name!=$n)' connections.json &&
jq -n --arg n "$CONNECTION_NAME" --arg b "$DIRECTORY_URL" --arg t "$DIRECTORY_URL/oauth2/token" \
 --arg c "$DIRECTORY_CLIENT_ID" --arg s "$DIRECTORY_CLIENT_SECRET" \
 '{name:$n,type:"http",http:{base_url:$b,authentication:{type:"oauth",token_url:$t,client_id:$c,client_secret:$s},searches:{get_users:{method:"GET",path:"/v2.0/Users/{value}"},user_by_id:{method:"GET",path:"/v2.0/Users/{value}",query:{attributes:"id,userName,displayName,active"}}}}}' > connection-sensitive.json &&
ibm-agentid create server-connections -d connection-sensitive.json && rm -f connection-sensitive.json
unset DIRECTORY_CLIENT_SECRET
```

**Expected:** New connection. For an existing connection retrieve it into a private file and inspect the two search definitions without displaying credentials:

**A.3 — Verify directory connection**

```bash
ibm-agentid get server-connections --name "$CONNECTION_NAME" -o json > connection-before.json &&
jq '{name,base_url:.http.base_url,searches:.http.searches}' connection-before.json
```

**Skip A.4 if both compatible searches exist; verify in A.3.** If `user_by_id` is missing and an administrator authorizes adding it, use the original secret and preserve all existing connection settings. Do not apply to a connection with secret references, masked or unreturned settings, or an incompatible search; ask the administrator to perform the approved update instead.

**A.4 — Add missing user lookup with approval**

```bash
read -rs -p 'Original directory client secret: ' DIRECTORY_CLIENT_SECRET; printf '\n'
jq -e '.http.searches|has("user_by_id")|not' connection-before.json &&
jq --arg s "$DIRECTORY_CLIENT_SECRET" '{name,type,http} | .http.authentication.client_secret=$s |
 .http.searches.user_by_id={method:"GET",path:"/v2.0/Users/{value}",query:{attributes:"id,userName,displayName,active"}}' \
 connection-before.json > connection-update-sensitive.json &&
ibm-agentid replace server-connections "$CONNECTION_NAME" -d connection-update-sensitive.json && rm -f connection-update-sensitive.json
unset DIRECTORY_CLIENT_SECRET
```

Repeat A.3 to verify both searches through CLI before proceeding. The `get_users` search must remain unchanged.

**Skip A.5 and A.6 if A.1 confirms strict owner validation already references this connection and `get_users`.** If strict owner validation is missing, prepare a registry update only after reviewing existing settings. Do not change a working shared registry to use a different directory.

**A.5 — Prepare registry update**

```bash
if [ "$REGISTRY_HTTP" = 200 ]; then
 jq --arg n "$CONNECTION_NAME" '.ownerValidation={enforcement:"strict",serverConnection:$n,searchType:"get_users"}' registry-before.json > registry-update.json
elif [ "$REGISTRY_HTTP" = 404 ] && jq -e '(.error=="CSINH2001E" and .error_description=="Registry configuration not found.") or (.error=="not_found" and .error_description=="registry configuration has not been set")' registry-before.json >/dev/null; then
 jq -n --arg n "$CONNECTION_NAME" '{ownerValidation:{enforcement:"strict",serverConnection:$n,searchType:"get_users"}}' > registry-update.json
else
 echo 'Unexpected registry response; stop.' >&2; false
fi
```

After administrator review of the entire proposed replacement, apply only if necessary:

**A.6 — Apply and verify registry configuration**

```bash
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" -H "Authorization: Bearer $IAI_ADMIN_TOKEN" \
 -H 'Content-Type: application/json' -X PUT "$IAI/v1.0/config/registry" --data-binary @registry-update.json -o registry-updated.json &&
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" -H "Authorization: Bearer $IAI_ADMIN_TOKEN" "$IAI/v1.0/config/registry" | jq '.ownerValidation'
```

**Expected:** Strict owner validation with the approved connection and `get_users` search.

## Provider signing, grants and directory link

**Skip B.2–B.4 if the provider already issues RS256 JWTs, publishes its signing key, and has both grants and the approved connection.** Verify using main guide Step 2.2. Verify the provider and JWKS before returning to the main guide. Read the full provider via REST, not a partial representation.

**B.1 — Read provider configuration**

```bash
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" -H "Authorization: Bearer $IAI_ADMIN_TOKEN" "$IAI/v1.0/oauth_providers/default" -o provider-before.json &&
jq '.token_settings|{access_token_type,signing_algorithm,signing_key_store,signing_key_label,grant_types,user_registry_connection,pre_mapping_rule_id}' provider-before.json
```

Only if **both** signing references are absent, and the administrator approves a new lab key, create a dedicated signing keystore. If either is set or the signing configuration differs, stop and use the existing administrator-approved key management procedure.

**B.2 — Import a signing key only if absent**

```bash
SIGNING_STORE="uc1-signing-$(date -u +%Y%m%dT%H%M%SZ)"
SIGNING_LABEL='signing-key'
jq -e '(.token_settings.signing_key_store//"")=="" and (.token_settings.signing_key_label//"")==""' provider-before.json &&
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 365 -subj '/CN=IAI-UC1-Lab-Signing' -keyout signing-private.pem -out signing-public.crt &&
jq -n --arg s "$SIGNING_STORE" --arg l "$SIGNING_LABEL" --rawfile cert signing-public.crt --rawfile key signing-private.pem \
 '{keystore_name:$s,keystore_type:"pem",keystore_data:({certificates:[{label:$l,content:$cert}],keys:[{label:$l,content:$key}]}|tojson)}' > store-sensitive.json &&
ibm-agentid create keystores -d store-sensitive.json && rm -f store-sensitive.json
```

Protect the private key. Prepare a replacement from the full current configuration, preserving existing fields and rules. For an already configured RS256 signer, preserve its references. For a new signing key, use the newly created store/label. Do not submit masked or incomplete provider settings.

**B.3 — Prepare approved provider changes**

```bash
if jq -e '(.token_settings.signing_key_store//"")=="" and (.token_settings.signing_key_label//"")==""' provider-before.json >/dev/null; then
 jq --arg s "${SIGNING_STORE:?}" --arg l "${SIGNING_LABEL:?}" '.token_settings.access_token_type="jwt"|.token_settings.signing_algorithm="RS256"|.token_settings.signing_key_store=$s|.token_settings.signing_key_label=$l' provider-before.json > provider-signing.json
elif jq -e '.token_settings.access_token_type=="jwt" and .token_settings.signing_algorithm=="RS256" and (.token_settings.signing_key_store//"")!="" and (.token_settings.signing_key_label//"")!=""' provider-before.json >/dev/null; then
 cp provider-before.json provider-signing.json
else
 echo 'Incompatible signing settings; stop.' >&2; false
fi &&
jq --arg n "$CONNECTION_NAME" --arg g "$EXCHANGE_GRANT" 'del(.created_at,.updated_at,.version)|.token_settings.grant_types=((.token_settings.grant_types//[])+["client_credentials",$g]|unique)|.token_settings.user_registry_connection=$n' provider-signing.json > provider-update.json
```

Only after approval and full review, apply the replacement if needed. This is a shared provider change; do not change existing token lifetimes, pre/post mapping rules or unrelated configuration.

**B.4 — Apply and verify provider changes**

```bash
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" -H "Authorization: Bearer $IAI_ADMIN_TOKEN" -H 'Content-Type: application/json' \
 -X PUT "$IAI/v1.0/oauth_providers/default" --data-binary @provider-update.json -o provider-updated.json &&
ibm-agentid get oauth-providers default -o json > provider.json &&
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" "$IAI/oauth2/jwks" -o jwks.json &&
jq -e --arg n "$CONNECTION_NAME" --arg g "$EXCHANGE_GRANT" --slurpfile j jwks.json '.token_settings as $t|select($t.access_token_type=="jwt" and $t.signing_algorithm=="RS256" and $t.user_registry_connection==$n and ($t.grant_types|index("client_credentials")!=null and index($g)!=null) and any($j[0].keys[]?;.kid==$t.signing_key_label))|.token_settings|{access_token_type,signing_algorithm,signing_key_label,grant_types,user_registry_connection}' provider.json
```

**Expected:** RS256 JWT, signing key in JWKS, both grants and approved connection. Return to the main guide, repeat Steps 2.1.3–2.4, then verify the owner and login in Steps 2.5–2.6 before proceeding to Step 3. If using an existing provider rule, inspect its client guard and ensure UC1 tokens are not modified unintentionally. Never delete it just to make UC1 work.
