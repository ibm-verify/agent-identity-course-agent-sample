# Onboard & secure a conversational AI agent with direct tool integration — standalone

This use case demonstrates how to onboard and secure a conversational AI agent using IBM Agent Identity standalone, while using IBM Verify SaaS for human authentication and directory services. The Course Agent uses direct tool integration to perform approved course operations on behalf of a signed-in user.

**Outcome:** A signed-in user can view available courses, enroll in an approved course and view their enrollments. IBM Verify authenticates the human; IBM Agent Identity standalone authenticates the registered agent and issues operation-specific delegated access tokens. The Course API validates the delegation before performing the operation.

## Before you begin

Complete the following prerequisites before starting Step 1. Review the architecture and workflow below to understand how each component is used. Keep the IBM Verify SaaS credentials separate from the IAI agent credentials.

| Requirement | What to prepare and why | Where to configure or verify |
|---|---|---|
| IBM Agent Identity standalone | Running, licensed server; management/OAuth URL and trusted CA. The local Docker example uses `https://localhost:8436` for management and OAuth, and `https://localhost:8437` for health. | Deployment and installation documentation; Step 1.3 |
| IBM Agent Identity CLI 1.0.0 | Install the CLI for the installed server release, configure the administrative OAuth client, log in and save the named context, login file, CA and `connection.env`. | **Installing and configuring the IBM Agent Identity CLI** in the product documentation; Step 1.2 |
| IBM Verify SaaS tenant | Obtain the actual tenant base URL (without `/oauth2`), such as `https://your-tenant.verify.ibm.com`. It provides human authentication and the user directory. | Step 2.1.1 |
| Directory API client | Obtain the ID and secret of a Verify API client authorized to read users. This credential enables owner verification and application SCIM lookups. It is not the IAI Identity client or Task client. | [Creating API clients](https://www.ibm.com/docs/en/security-verify?topic=access-creating-api-clients), [Access entitlements](https://www.ibm.com/docs/en/security-verify?topic=access-entitlements); Step 2.5 |
| Human identities | Obtain the immutable SCIM ID of an active directory user who will own the agent and sign in to this use case. Know their login username (e.g. `scott`); ASCII case variants such as `Scott` are accepted. Identify a different existing directory user for the cross-user scenario. | IBM Verify directory; Steps 2.5 and 2.6 |
| IAI directory and registry | Compatible server connection with `get_users` and `user_by_id`, and strict owner validation. IAI uses these for owner and external human subject resolution. | Steps 2.1.3–2.3; [configure missing shared prerequisites](shared-prerequisites.md) if needed |
| IAI OAuth provider | RS256 JWT signing, published JWKS, Client Credentials and Token Exchange grants, and the correct directory connection. | Step 2.2; [configure missing shared prerequisites](shared-prerequisites.md) if needed |
| Local utilities | Bash, curl 7.76 or later, jq, OpenSSL and Python 3.10+ with venv. Use macOS/Linux or WSL on Windows. Node.js is optional for the offline rule tests. | Step 1.1.1 and Step 1.4 |
| Application port | Local port 8000 available; the human application uses callback `http://localhost:8000/callback`. | Steps 4, 7 and 8 |
| Gemini (optional) | API key and an available model only if you enable the LLM intent classifier. The use case also supports deterministic parsing. | Step 8 |

**If you already have a compatible IAI directory connection, strict registry policy and OAuth signing configuration, do not recreate them. Verify them in Steps 2.1.3–2.3.** If any shared prerequisite is missing, complete the relevant section of [shared prerequisites](shared-prerequisites.md), then repeat Step 2. Do not overwrite existing shared settings.

### Resources created during this use case

A new UC1 Course agent (Step 3), a dedicated Verify human application (Step 4), and its standalone configuration (Step 5). Step 6 creates or reuses the external JWT token type, authorization details type (ADT), JavaScript rules and the IAI Identity and Task OAuth clients. You do not need to create these clients in advance. The Verify human application issues a signed RS256 access token with the verified SCIM `sub`, the subject client audience, course scopes and the `may_act` delegation claim for the registered IAI Agent ID. An introspection-only claim mapping is insufficient.

## Standalone architecture

![UC1 standalone architecture — human identity, agent identity and delegated course authorization](images/uc1-standalone-architecture.png)

IBM Verify authenticates the human and provides directory information. IBM Agent Identity standalone registers the agent, authenticates its Identity client and evaluates the Task client's token exchange using the ADT and JavaScript policies. The Course Agent application constructs the requested authorization details; its Course API verifies the delegated token and enforces the resource policy.

| Directory operation | Component performing the lookup | Purpose |
|---|---|---|
| Agent owner validation | IAI Agent Registry via the configured server connection (`get_users`) | Resolve the exact owner SCIM ID and validate ownership during registration. |
| Human subject resolution | IAI OAuth provider via the configured user registry connection (`user_by_id`) | Resolve the external human subject during delegated authorization. |
| Named user in a prompt | Course Agent application via the IBM Verify SCIM API (`/v2.0/Users`) | Resolve a name such as Rick to a directory user before token exchange. The application uses the Verify API client in `.env.standalone.local`, not the IAI server connection. |

## Task workflow

```mermaid
flowchart LR
  A[Connect and check prerequisites] --> B[Register a dedicated agent]
  B --> C[Configure Verify human application]
  C --> D[Prepare standalone environment]
  D --> E[Create trust, ADT, rules and clients]
  E --> F[Validate token exchange]
  F --> G[Run course application]
```

## Understand the authorization flow

- Human authentication with Authorization Code + PKCE in Verify.
- Agent registration, client-credentials authentication and on-behalf-of token exchange in standalone IAI.
- Rich Authorization Requests (RAR) and server-enforced least-privilege scopes.
- Delegated access token validation, self-service enrollment, cross-user denial and agent suspension.

```mermaid
sequenceDiagram
    participant U as Human user
    participant A as Course Agent
    participant V as IBM Verify
    participant I as IBM Agent Identity standalone
    participant C as Course API
    U->>A: Login
    A->>V: Authorization Code + PKCE
    V-->>A: Signed human ID and access tokens
    U->>A: Course request
    A->>A: Classify action and construct RAR
    opt Named user
        A->>V: SCIM user resolution
        V-->>A: User identity
    end
    A->>I: Identity client credentials
    I-->>A: Actor token
    A->>I: Task client: subject + actor + RAR + requested scope
    I->>I: Validate identities, derive scope, enforce task policy
    I-->>A: Delegated JWT or denial
    A->>I: Introspect delegated token
    A->>C: Verified token and operation
    C-->>U: Course result or access denied
```

## Step 1 — Connect and install application dependencies

Use Bash on macOS or Linux (including WSL on Windows). Run one numbered command block at a time in the same terminal; stop on unexpected output. For non-secret inputs, replace the quoted placeholders with your actual values before running the commands. Do not paste real secrets into shell commands or shell history.

**1.1 — Open Bash**

```bash
bash
```

**1.1.1 — Verify required utilities**

```bash
if command -v ibm-agentid >/dev/null && command -v bash >/dev/null &&
   command -v curl >/dev/null && command -v jq >/dev/null &&
   command -v openssl >/dev/null && command -v python3 >/dev/null; then
  ibm-agentid --version
  python3 --version
  curl --version | head -n 1
  jq --version
  openssl version
  echo "PASS: Required commands are available."
else
  echo "FAIL: Install the missing prerequisite utilities." >&2
  false
fi
```

**Expected:** Installed utility versions and PASS. Confirm CLI 1.0.0 for the release, curl 7.76 or later and Python 3.10 or later.

### 1.1.2 — Prepare the trusted IAI certificate (if needed)

Follow the certificate-management steps in *Installing and configuring the IBM Agent Identity CLI* in the product documentation. The CLI login file and `connection.env` must reference the trusted certificate for the intended IAI deployment.

**Skip the following commands if you already have the correct certificate.** For the local Docker example only, where the server certificate is the configured trust certificate, identify the running AIS container:

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
```

Replace `<container-name>` with its exact name. Copy the certificate to the CLI directory if it does not already exist:

```bash
mkdir -p "$HOME/iai-cli" &&
if [ -e "$HOME/iai-cli/iai-tls.crt" ]; then
  echo 'Certificate already exists; verify it matches this deployment before proceeding.'
else
  docker cp "<container-name>:/var/ais/certs/server.crt" \
    "$HOME/iai-cli/iai-tls.crt"
fi
```

For this local example, configure `IAI_CA_CERT` in `connection.env` and the CLI login file's `tls.ca_cert` to reference `$HOME/iai-cli/iai-tls.crt` (use the expanded absolute path in the login file). For a remote or CA-signed deployment, use the administrator-provided trusted CA or CA bundle instead. Do not overwrite an existing trusted certificate without verifying the intended deployment.

**Expected:** A readable trusted certificate at the configured path. Complete the CLI connection setup before Step 1.2.

**1.2 — Connect to IAI**

Navigate to the root of the cloned or extracted `agent-identity-course-agent-sample` repository, not its `standalone` subdirectory. If you are already in the repository root, skip the `cd` command. Otherwise replace the example path with the actual location on your machine.

```bash
cd "/path/to/agent-identity-course-agent-sample"
```

Verify the repository root before saving `UC1_ROOT` and connecting to IAI. The directory may have a different name if you extracted a ZIP archive.

```bash
if [ -f "$PWD/standalone/prepare.py" ] && [ -f "$PWD/standalone/README.md" ] && [ -f "$PWD/.env.standalone.example" ]; then
  export UC1_ROOT="$PWD"
  printf 'PASS: Repository root: %s\n' "$UC1_ROOT"
else
  unset UC1_ROOT
  echo 'FAIL: Navigate to the agent-identity-course-agent-sample repository root.' >&2
  false
fi
```

Continue only after PASS.

```bash
test -f "${UC1_ROOT:?}/standalone/prepare.py" &&
source "$HOME/iai-cli/connection.env" &&
unset IBM_AGENTID_SERVER IBM_AGENTID_TOKEN IBM_AGENTID_CONTEXT &&
test -r "${IAI_LOGIN_FILE:?}" && test -r "${IAI_CA_CERT:?}" &&
ibm-agentid login -d "$IAI_LOGIN_FILE" --context "$IAI_CONTEXT" &&
ibm-agentid context use "$IAI_CONTEXT" &&
printf 'Deployment: %s; context: %s\n' "$IAI" "$IAI_CONTEXT"
```

**Expected:** Intended IAI deployment and context (e.g. `https://localhost:8436`, `iai-local`). If the file or context is missing, complete the CLI installation and connection setup before repeating Step 1.2. Do not continue if the server is wrong.

Check server health on the configured internal service endpoint, not the OAuth endpoint. Verify the trusted certificate from [Step 1.1.2 — Prepare the trusted IAI certificate](#112--prepare-the-trusted-iai-certificate-if-needed) and the `IAI_CA_CERT` loaded in Step 1.2. The following is the local Docker example.

**1.3 — Check server health**

```bash
export IAI_INTERNAL=https://localhost:8437
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" "$IAI_INTERNAL/healthcheck" | jq -e 'select(.status=="good")|{status,components:[.components[]|{name,status}]}'
```

**Expected:** `good`, with healthy database and cache components. If the internal endpoint is not exposed to the workstation, use the deployment administrator’s health check procedure; do not query `/healthcheck` on the management/OAuth port.

**1.4 — Install dependencies**

```bash
cd "$UC1_ROOT"
python3 -m venv .venv && source .venv/bin/activate &&
python -m pip install -r standalone/requirements.txt
```

**Expected:** Dependencies installed, including PyJWT and Jinja2 (already used by the published sample). The SaaS requirements file is untouched.

Create a private directory for provisioning diagnostics outside Git. All subsequent CLI commands should be run with this terminal/context.

**1.5 — Create private workspace**

```bash
umask 077
set -o pipefail
export UC1_WORK=$(mktemp -d "$HOME/iai-uc1.XXXXXXXX")
cd "$UC1_WORK"
printf 'Private workspace: %s\n' "$UC1_WORK"
```

**Expected:** A private workspace path. Do not upload its contents or real `.env.standalone.local`.

## Step 2 — Verify directory, signing and grants

Set the actual IBM Verify tenant URL and SCIM owner ID before checking the IAI configuration. Replace the quoted placeholders with the real values from the prerequisites before executing each block. Do not retain angle brackets. Non-secret values are set directly; only secrets are entered interactively.

**2.1.1 — Set the Verify directory URL**

```bash
export DIRECTORY_URL="<actual-HTTPS-Verify-tenant-URL>"
export DIRECTORY_URL="${DIRECTORY_URL%/}"
if python -c 'import sys; from urllib.parse import urlsplit; v=sys.argv[1]; u=urlsplit(v); sys.exit(not (u.scheme=="https" and u.hostname and u.path=="" and not any((u.username,u.password,u.query,u.fragment)) and not any(c in v for c in "<> "))) ' "$DIRECTORY_URL"; then
  printf 'PASS: Directory URL configured: %s\n' "$DIRECTORY_URL"
else
  echo 'FAIL: Enter the actual HTTPS Verify tenant URL, without /oauth2.' >&2
  false
fi
```

**Expected:** `PASS: Directory URL configured: https://your-tenant.verify.ibm.com` (your actual tenant URL).

**2.1.2 — Set the owner SCIM ID**

Obtain the ID from the IBM Verify directory user record or its SCIM response (`id`), not the display name or login name. The directory lookup in Step 2.5 verifies this value before agent registration.

```bash
export AGENT_OWNER="<actual-Verify-SCIM-user-id>"
export EXCHANGE_GRANT='urn:ietf:params:oauth:grant-type:token-exchange'
if python -c 'import sys,re; v=sys.argv[1]; sys.exit(not(v and not re.search(r"[;|`$\\<>\s]",v)))' "$AGENT_OWNER"; then
  printf 'PASS: Owner ID configured: %s\n' "$AGENT_OWNER"
else
  echo 'FAIL: Enter an actual SCIM ID, not a placeholder or username.' >&2
  false
fi
```

**Expected:** The supplied SCIM ID and a PASS message. This checks the input format; Step 2.5 checks the actual directory record.

**2.1.3 — Read registry configuration**

```bash
IAI_ADMIN_TOKEN=$(ibm-agentid login -d "$IAI_LOGIN_FILE" --no-save --print-token) &&
export IAI_ADMIN_TOKEN &&
REGISTRY_HTTP=$(curl -sS --cacert "$IAI_CA_CERT" \
  -H "Authorization: Bearer ${IAI_ADMIN_TOKEN:?}" \
  "$IAI/v1.0/config/registry" -o registry.json -w '%{http_code}') &&
printf 'Registry HTTP %s\n' "$REGISTRY_HTTP" &&
if [ "$REGISTRY_HTTP" = 200 ]; then jq '.ownerValidation' registry.json; else jq '{error,error_description}' registry.json; fi
```

**Expected:** HTTP 200 with `enforcement: strict`, the approved directory connection, and `searchType: get_users`. HTTP 404 with `CSINH2001E` and `Registry configuration not found.` (or `not_found` and `registry configuration has not been set`) means the registry has not been initialized. This is expected on a fresh installation. Complete [shared prerequisites, section A](shared-prerequisites.md#directory-connection-and-owner-policy) to initialize the registry, then repeat Steps 2.1.3–2.3. Stop on an unrelated error; do not change the API endpoint based on HTTP 404 alone.

Inspect the configured provider and published signing key. The default signing keystore and key may already be configured.

**2.2 — Read provider and JWKS**

```bash
ibm-agentid get oauth-providers default -o json > provider.json &&
jq '.token_settings | {access_token_type,signing_algorithm,signing_key_store,signing_key_label,grant_types,user_registry_connection,pre_mapping_rule_id}' provider.json &&
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" "$IAI/oauth2/jwks" -o jwks.json &&
jq '{keys:[.keys[]|{kid,kty,alg}]}' jwks.json
```

**Expected:** JWT / RS256, both `client_credentials` and token-exchange grants, matching published signing key, and the approved `user_registry_connection`. Inspect any shared provider mapping; it must be guarded so that it does not modify unrelated UC1 tokens. Do not remove an existing shared mapping.

Verify both directory searches. **If the registry is not initialized or the directory connection is missing, skip this block until you complete [shared prerequisites, section A](shared-prerequisites.md#directory-connection-and-owner-policy).** Then repeat Steps 2.1.3–2.3.

**2.3 — Verify directory searches**

```bash
CONNECTION_NAME=$(jq -er '.ownerValidation.serverConnection' registry.json) &&
ibm-agentid get server-connections --name "$CONNECTION_NAME" -o json > connection.json &&
jq '{name,base_url:.http.base_url,searches:.http.searches}' connection.json
```

**Expected:** The intended Verify tenant and GET searches `get_users` and `user_by_id` for `/v2.0/Users/{value}`. **Skip [shared prerequisite configuration](shared-prerequisites.md) if Steps 2.1.3–2.3 all match.** If any are missing, follow the linked procedure, then repeat Steps 2.1.3–2.3 before proceeding to Step 2.4.

Discover both authorization servers independently. `DIRECTORY_URL` must be the actual tenant URL set in Step 2.1.1. Do not interchange the endpoints.

**2.4 — Discover OAuth endpoints**

```bash
curl --fail-with-body -sS "${DIRECTORY_URL:?}/oauth2/.well-known/openid-configuration" -o verify-discovery.json &&
curl --fail-with-body -sS --cacert "$IAI_CA_CERT" "$IAI/oauth2/.well-known/openid-configuration" -o iai-discovery.json &&
jq '{issuer,authorization_endpoint,token_endpoint,jwks_uri,introspection_endpoint}' verify-discovery.json &&
jq '{issuer,token_endpoint,jwks_uri,introspection_endpoint}' iai-discovery.json
```

**Expected:** Two different issuers, each belonging to its configured server. Use these actual endpoints in Step 5. If IAI is reached by a different hostname, its CA, issuer and published metadata must agree with that hostname.

### Verify the human identity before registration

Use the approved Verify directory API client from the prerequisites. These are the credentials the Course Agent uses for named-user lookup; they may be different from those stored in the IAI server connection. Do not use the IAI Identity or Task client credentials here.

**2.5.1 — Enter the Verify directory API credentials**

```bash
export VERIFY_MANAGEMENT_CLIENT_ID="<actual-Verify-directory-API-client-id>"
export VERIFY_MANAGEMENT_SCOPES=""  # Set approved scopes if required.
```

Run the following secret-input block separately in the interactive terminal. Enter the actual secret only at the prompt and press Enter. Input is not echoed; `/dev/tty` reads directly from the terminal rather than from pasted commands. Do not enable shell tracing (`set -x`).

```bash
unset VERIFY_MANAGEMENT_CLIENT_SECRET
printf 'Verify directory API client secret: '
if IFS= read -r -s VERIFY_MANAGEMENT_CLIENT_SECRET < /dev/tty; then
  printf '\n'
else
  printf '\n' >&2
  unset VERIFY_MANAGEMENT_CLIENT_SECRET
  echo 'FAIL: Could not read the secret from the terminal.' >&2
  false
fi
```

Then validate the inputs without printing the secret:

```bash
if [[ -n "$VERIFY_MANAGEMENT_CLIENT_ID" && -n "$VERIFY_MANAGEMENT_CLIENT_SECRET" &&
      "$VERIFY_MANAGEMENT_CLIENT_ID" != *'<'* && "$VERIFY_MANAGEMENT_CLIENT_SECRET" != *'<'* ]]; then
  echo 'PASS: Directory API credentials supplied.'
else
  echo 'FAIL: Enter the actual Verify API client credentials.' >&2
  false
fi
```

**Expected:** PASS; the secret is not displayed. Use these same approved values in `.env.standalone.local` at Step 5.3.

**2.5.2 — Retrieve and verify the owner from IBM Verify**

Obtain a Verify API access token and retrieve the SCIM record. The requested ID must match exactly and the user must be active.

```bash
SCOPE_ARGS=()
if [[ -n "$VERIFY_MANAGEMENT_SCOPES" ]]; then
  SCOPE_ARGS=(--data-urlencode "scope=$VERIFY_MANAGEMENT_SCOPES")
fi
if VERIFY_API_TOKEN_ENDPOINT=$(jq -er --arg base "${DIRECTORY_URL:?}" 'select(.issuer==($base+"/oauth2") and .token_endpoint==($base+"/oauth2/token"))|.token_endpoint' verify-discovery.json) &&
   OWNER_PATH=$(jq -nr --arg id "${AGENT_OWNER:?}" '$id|@uri') &&
   DIRECTORY_TOKEN=$(curl -q --fail-with-body -sS \
    --data-urlencode grant_type=client_credentials \
    --data-urlencode "client_id=${VERIFY_MANAGEMENT_CLIENT_ID:?}" \
    --data-urlencode "client_secret=${VERIFY_MANAGEMENT_CLIENT_SECRET:?}" \
    "${SCOPE_ARGS[@]}" "${VERIFY_API_TOKEN_ENDPOINT:?}" | jq -er '.access_token|select(type=="string" and length>0)') &&
   curl -q --fail-with-body -sS \
    -H "Authorization: Bearer ${DIRECTORY_TOKEN:?}" \
    "${DIRECTORY_URL:?}/v2.0/Users/${OWNER_PATH:?}" -o directory-owner.json &&
   jq -e --arg id "$AGENT_OWNER" '.id==$id and .active==true and (.userName|type=="string" and length>0)' directory-owner.json >/dev/null; then
  jq '{id,userName,active}' directory-owner.json
  unset DIRECTORY_TOKEN
  echo 'PASS: Agent owner exists and is active.'
else
  unset DIRECTORY_TOKEN
  echo 'FAIL: Owner verification failed; check directory credentials, entitlement and exact SCIM ID.' >&2
  false
fi
```

**Expected:** The actual owner SCIM ID, username and `active: true`, followed by `PASS: Agent owner exists and is active.` If verification fails, correct the inputs in Steps 2.1.2 and 2.5.1 and repeat Step 2.5.2. Do not continue to registration until the PASS is displayed.

**2.6 — Export and verify the human login**

Set the human login label used by the allowlist and RAR. The example uses the owner as the signed-in human. Use the verified `userName` (for example, `scott` or `Scott`). ASCII case differences are accepted for this exact SCIM ID; the ID itself must always match exactly. The ID token should return this login in `preferred_username` (or the matching `email`/`sub` fallback). If your Verify application emits a different label, configure its claims appropriately before the live test in Step 7.

```bash
export HUMAN_LOGIN="<verified-Verify-login-username>"
if jq -e --arg id "${AGENT_OWNER:?}" --arg name "$HUMAN_LOGIN" '
  .id==$id and .active==true and ($name|length>0) and
  (.userName==$name or ((.userName|explode|all(.[]; .<=127)) and
     ($name|explode|all(.[]; .<=127)) and (.userName|ascii_downcase)==($name|ascii_downcase)))
' directory-owner.json >/dev/null; then
  jq -nc --arg id "$AGENT_OWNER" --arg name "$HUMAN_LOGIN" '{($id):$name}'
  echo 'PASS: Human login matches the verified directory user.'
else
  echo 'FAIL: Use the verified directory username (case-insensitive for ASCII).' >&2
  false
fi
```

**Expected:** A JSON mapping of the exact SCIM ID to the configured login label, followed by PASS. Record this mapping for `IAI_ALLOWED_USERS_JSON` in Step 5.3. Do not use an unresolved placeholder.

## Step 3 — Register and activate the Course Agent

Register a dedicated Course Agent after completing Steps 2.5.2 and 2.6. **If resuming a dedicated UC1 agent from this package, skip Steps 3.1 and 3.2 after setting `AGENT_ID` to the exact previously recorded ID and verifying it is ACTIVE in Step 3.3.** Do not reuse an agent or incompatible rules belonging to another use case. Registry ownership is distinct from authorization to act for a human.

**3.1 — Register dedicated agent**

```bash
export AGENT_NAME="UC1 Course Agent $(date -u +%Y%m%dT%H%M%SZ)"
jq -e --arg id "${AGENT_OWNER:?}" --arg name "${HUMAN_LOGIN:?}" '
  .id==$id and .active==true and
  (.userName==$name or ((.userName|explode|all(.[]; .<=127)) and
     ($name|explode|all(.[]; .<=127)) and (.userName|ascii_downcase)==($name|ascii_downcase)))
' "$UC1_WORK/directory-owner.json" >/dev/null &&
echo 'PASS: Verified owner and human login.' &&
ibm-agentid get agents --search "$AGENT_NAME" -o json > agent-search.json &&
jq -e 'type=="array" and length==0' agent-search.json >/dev/null &&
echo 'PASS: Agent name is available.' &&
jq -n --arg n "$AGENT_NAME" --arg o "$AGENT_OWNER" \
  '{schemas:["urn:ietf:params:scim:schemas:core:ibm:2.0:Agent"],displayName:$n,description:"UC1 standalone course agent",owners:[{value:$o,type:"User"}]}' > agent-create.json &&
ibm-agentid create agents -d agent-create.json -o json > agent-created.json &&
export AGENT_ID=$(jq -er '.id' agent-created.json) &&
jq '{id,displayName,status,owners}' agent-created.json
```

**Expected:** New Agent ID and `UNDER_REVIEW` (or `ACTIVE` if approved automatically). If a command returns an unexpected status, stop; never activate an unrelated agent.

**3.2 — Activate after approval**

```bash
if [ "$(jq -r .status agent-created.json)" = UNDER_REVIEW ]; then
  printf 'status: ACTIVE\n' > agent-status.yaml
  ibm-agentid patch agents "$AGENT_ID" -d agent-status.yaml
elif [ "$(jq -r .status agent-created.json)" != ACTIVE ]; then
  echo 'Unexpected status; stop.' >&2; false
fi
```

**3.3 — Verify agent**

```bash
ibm-agentid get agents "$AGENT_ID" -o json > agent.json &&
jq -e --arg a "$AGENT_ID" --arg o "$AGENT_OWNER" 'select(.id==$a and .status=="ACTIVE" and any(.owners[]?;.value==$o and .type=="User"))|{id,status,owners}' agent.json
```

**Expected:** `ACTIVE`, with the approved owner. Record the Agent ID. To resume an interrupted setup, explicitly recover this exact ID from `agent-created.json`, not by creating another agent.

## Step 4 — Configure the human subject application in IBM Verify

**If you already created a dedicated standalone human application for this exact Agent ID, skip creation and verify every setting below, including the signed access-token mapping.** Otherwise, create a new confidential OpenID Connect application named `UC1_standalone_subject`. Use the existing Verify UI procedure in [SaaS Step 4](../README.md#step-4--configure-the-human-subject-application) as the navigation reference, with the following standalone differences.

| Setting | Standalone value |
|---|---|
| Grant | Authorization Code |
| PKCE | Required; S256 |
| Redirect | `http://localhost:8000/callback` |
| Client authentication | `client_secret_post` |
| Access token format/signature | Signed JWT, RS256 |
| Scopes | `openid profile email course.read course.enroll` |
| ID and access token subject | Same Verify SCIM ID (`sub`) |
| Access token audience | Subject application's client ID (may be one of multiple audiences) |
| Entitlements | Approved test human(s) only |
| Delegation | `may_act` JSON object in the **signed access token** |

Configure the Verify custom mapping for access-token claims so that the actual signed access token contains `may_act: {"sub":"<IAI Agent ID>"}`. Use the new IAI Agent ID, not the identity OAuth client ID and not the SaaS Agent ID. For external JWT trust, adding the mapping **only** to introspection is not sufficient. In the application Sign-on endpoint configuration, configure the access-token/JWT attribute mapping (not only Introspect). Set target attribute `may_act` with a Custom rule whose value is the JSON object `{"sub":"<IAI Agent ID>"}`. If your tenant UI differs, use its JWT access-token custom claim configuration. Verify the actual signed claim in Step 7. Keep the ID-token login label available to the sample. If the ID token and access token have different subject formats, configure them to the same verified SCIM ID; the sample deliberately rejects mismatches.

**4.1 — Prepare may_act claim**

```bash
jq -n --arg a "$AGENT_ID" '{may_act:{sub:$a}}'
```

**Expected:** Mapping example for this agent. The mapping target is `may_act`; its value is the inner object, not the entire wrapper. Record the new subject client ID and original secret. Ensure both `course.read` and `course.enroll` are permitted on the human application (configure the custom scopes in Verify if absent); scope derivation in IAI cannot grant authority the human does not have. Do not change the existing SaaS application, its consent CEL rule, or its actor association. For additional guidance see [Managing application entitlements](https://www.ibm.com/docs/en/security-verify?topic=applications-managing-application-entitlements-by-administrator-application-owner) and [OAuth token exchange](https://docs.verify.ibm.com/verify/docs/oauth-20-token-exchange).

For the existing directory API client, verify its user-read entitlement and that both the intended user and the second user used in Test D exist. A separate directory client is recommended; it must not use IAI administrator credentials at runtime.

## Step 5 — Configure the standalone environment

Return to the repository root. **Skip Step 5.1 if `.env.standalone.local` already exists. Review its values against the configuration table in Step 5.3.** Keep your old `.env` intact. Do not source the dotenv file as shell code.

**5.1 — Create standalone configuration**

```bash
cd "$UC1_ROOT"
(umask 077; set -o noclobber; cat .env.standalone.example > .env.standalone.local) &&
chmod 600 .env.standalone.local
```

**Expected:** A new private `.env.standalone.local`. If it exists, review the existing file instead of overwriting it.

Generate three independent secrets in a private local file for the new clients and session. The client IDs are derived from the verified Agent ID. **Skip Step 5.2.1 if the private secret file or clients already exist. Load the original secrets in Step 5.2.2; do not regenerate credentials when resuming.** If resuming from a different workspace, use the original private secret file path or recover the original values from your secure local configuration. Do not create replacement credentials for existing clients.

**5.2.1 — Generate and save private client and session secrets**

```bash
(umask 077; set -o noclobber;
 for name in SESSION_SECRET ACTOR_CLIENT_SECRET STS_CLIENT_SECRET; do
   value=$(openssl rand -hex 32) || exit 1
   printf '%s=%s\n' "$name" "$value"
 done > "$UC1_WORK/uc1-secrets.txt") &&
printf 'PASS: Secrets saved in private file: %s\n' "$UC1_WORK/uc1-secrets.txt"
```

**Expected:** A private file containing three independent secrets. If the file already exists, do not overwrite it.

**5.2.2 — Load secrets and display the client IDs and allowlist**

```bash
source "$UC1_WORK/uc1-secrets.txt" &&
test -n "${SESSION_SECRET:?}" && test -n "${ACTOR_CLIENT_SECRET:?}" &&
test -n "${STS_CLIENT_SECRET:?}" &&
printf 'ACTOR_CLIENT_ID=identity-%s\nSTS_CLIENT_ID=task-%s\n' "${AGENT_ID:?}" "$AGENT_ID" &&
printf 'IAI_ALLOWED_USERS_JSON=\x27%s\x27\n' "$(jq -nc --arg id "${AGENT_OWNER:?}" --arg name "${HUMAN_LOGIN:?}" '{($id):$name}')" &&
echo 'PASS: Required generated secrets loaded.'
```

**Expected:** Identity and Task client IDs, the approved human mapping, and PASS. The three secret values remain available in the local shell and private file. Use a private local editor to copy them into the standalone environment.

**5.2.3 — Display generated secrets locally (optional)**

**Skip this step if you are sharing or recording the terminal.** If you prefer to copy the values from the terminal instead of opening the text file, display them only in a private local session. Never share this output or include it in logs or screenshots.

```bash
cat "$UC1_WORK/uc1-secrets.txt"
```

**Expected:** The three local `NAME=value` lines. Keep the values confidential.

### 5.3 — Populate the standalone environment

Open `.env.standalone.local` in your local editor and replace the placeholders using the following table. The application reads this file, not the shell values; the original `.env` is not used for the standalone deployment. Copy the discovery values from Step 2.4, directory API settings from Step 2.5.1, approved mapping from Step 2.6, agent details from Step 3, human application credentials from Step 4 and generated values from Step 5.2.2 (or Step 5.2.3). If an existing client is reused, use its original secret.

| Variables | Source |
|---|---|
| `VERIFY_ISSUER`, `VERIFY_AUTHORIZATION_ENDPOINT`, `VERIFY_TOKEN_ENDPOINT`, `VERIFY_JWKS_URI`, `VERIFY_INTROSPECTION_ENDPOINT` | `verify-discovery.json` |
| `SUBJECT_CLIENT_ID`, `SUBJECT_CLIENT_SECRET` | New Verify human application |
| `SUBJECT_REDIRECT_URI`, `SUBJECT_SCOPES` | Step 4; retain the exact callback and scopes |
| `VERIFY_MANAGEMENT_CLIENT_ID`, `VERIFY_MANAGEMENT_CLIENT_SECRET`, `VERIFY_MANAGEMENT_SCOPES` | Approved Verify user-read API client entered in Step 2.5.1; leave scopes empty if not required |
| `AGENT_ID` | Step 3 |
| `ACTOR_CLIENT_ID`, `ACTOR_CLIENT_SECRET` | `identity-<AgentID>`, generated secret |
| `STS_CLIENT_ID`, `STS_CLIENT_SECRET` | IAI Agent Task OAuth client: `task-<actual Agent ID>` and its generated secret; created by Step 6 (or original credentials if reused) |
| `IAI_ISSUER`, `IAI_TOKEN_ENDPOINT`, `IAI_JWKS_URI`, `IAI_INTROSPECTION_ENDPOINT` | `iai-discovery.json` |
| `IAI_CA_CERT` | Absolute path or `~/iai-cli/iai-tls.crt` matching the IAI server |
| `IAI_SUBJECT_TOKEN_TYPE` | `urn:ibm:verify:human-jwt` (or approved matching registered type name) |
| `IAI_ALLOWED_USERS_JSON` | Single-quoted JSON mapping printed in Steps 2.6 and 5.2.2, e.g. `'{"example-user-id":"scott"}'` (illustrative) |
| `SESSION_SECRET` | Generated secret |
| `USE_LLM` | `false` initially |
| `AGENT_ADT_TYPE`, `COURSE_API_AUDIENCE` | Keep the template values |

**What does STS mean here?** `STS_CLIENT_ID` and `STS_CLIENT_SECRET` are historical application variable names for the OAuth client that performs token exchange. There is no separate STS service or STS installation. In standalone, replace `<AGENT_ID>` in `STS_CLIENT_ID=task-<AGENT_ID>` with the actual ID from Step 3; use the corresponding generated Task client secret. For example, Agent ID `abc123` gives `ACTOR_CLIENT_ID=identity-abc123` and `STS_CLIENT_ID=task-abc123`. Both clients are created in IAI, and token exchange uses `IAI_TOKEN_ENDPOINT`, not `VERIFY_TOKEN_ENDPOINT`. Keep these variable names for application compatibility. Quote the space-separated `SUBJECT_SCOPES` value as shown in the template.

The allowlist makes this tutorial explicitly bind the human SCIM ID to the display identity used in RAR and the original demo course database. Add approved humans to the map **before provisioning**, if needed; each must have unique normalized usernames. The agent owner need not be every user in the map. For later changes, the task policy and app must be updated together through an administrator-approved change, not by editing the local allowlist alone.

Do not set `ACTOR_SCOPES` to a course scope. The standalone implementation does not use `STS_REQUESTED_SCOPE` or `ACTOR_SCOPES`; identity-only and task grants are separate. No `IAI_DEPLOYMENT` entry is needed inside the file; startup selection is explicit.

**5.4 — Verify the standalone environment before provisioning**

Check that the file contains all required values, with no unresolved placeholders, and that the configured Agent ID and owner mapping match the identity prepared above. The command prints only PASS or a configuration error, not credentials.

```bash
cd "$UC1_ROOT" &&
UC1_EXPECTED_AGENT="${AGENT_ID:?}" UC1_EXPECTED_OWNER="${AGENT_OWNER:?}" UC1_EXPECTED_LOGIN="${HUMAN_LOGIN:?}" \
python -c 'import os; from standalone.environment import load_environment, canonical_username; load_environment(); canonical_username(os.environ["UC1_EXPECTED_OWNER"], os.environ["UC1_EXPECTED_LOGIN"]); ok=os.environ["AGENT_ID"]==os.environ["UC1_EXPECTED_AGENT"]; print("PASS: Standalone configuration is ready." if ok else "FAIL: Agent ID or owner/login mapping differs from Steps 2 and 3."); raise SystemExit(0 if ok else 1)'
```

**Expected:** `PASS: Standalone configuration is ready.` If a required value is missing or incorrect, edit the file and repeat Step 5.4.

## Step 6 — Create external token trust, ADT, rules and OAuth clients

The provisioning helper uses CLI for agent, external token trust, ADT, rules and Identity client creation. It uses management REST for complete provider/registry/client read-back and the Task client’s full extension and policy bindings. It never replaces existing objects, never changes the default provider, and first checks directory, signing, context and discovery. The CLI must be logged in to the intended context. **If all resources already match, both commands are safe to repeat: the helper reuses compatible resources without changing their configuration.**

**6.1 — Preview provisioning plan**

```bash
cd "$UC1_ROOT"
python -m standalone.prepare
```

**Expected:** `PASS: discovery, signing, grants, directory and agent readiness`, followed by a plan indicating which objects will be created or reused. No server resources are changed during this dry run (CLI context may be selected). Stop if an existing object differs from the required configuration. If a shared provider rule is reported, review its source before proceeding.

**6.2 — Create missing resources**

```bash
python -m standalone.prepare --apply
```

**Expected:** `PASS: UC1 resource read-back`. New objects are scoped to this agent except the reusable external token type and ADT. A compatible existing object is reused; an incompatible object stops the operation. If provisioning fails partway through, inspect inventory and rerun the dry run using the same environment and original secrets. Do not delete unrelated resources.

### Why this implements least privilege

The task client supports only token exchange and the two course scopes as its permission ceiling. It requires an actor, retains default `may_act` validation, and allows only the UC1 ADT. Identity and Task clients authenticate with HTTP Basic against IAI. The external JWT token type validates Verify's RS256 signature and maps `sub` to the directory user. The original SaaS ADT business schema is reused exactly.

| Action (RAR `operationDetails.action`) | Scope issued | Conditions |
|---|---|---|
| `list_available_courses` | `course.read` | `courseId=ALL` |
| `list_enrolled_courses` | `course.read` | `courseId=ALL`; Course API checks self-service |
| `enroll_course` | `course.enroll` | Recognized course ID and self-service |
| Delete, unknown action, missing/extra RAR | None | Denied |

```mermaid
flowchart LR
  R[Single RAR action] --> E[IAI request enrichment]
  E --> P[IAI token access policy]
  P -->|Approved identity + exact scope + detail| T[Delegated JWT: one scope]
  P -->|Invalid or excessive| D[Access denied]
  T --> V[Signature + active token + claim checks]
  V --> C[Original Course API]
```

- [common.js](policies/common.js) independently derives the minimum scope, validates exact RAR structure, the permitted human/client/issuer, the agent/client relationship, the human scope and delegation. The RAR creator is the **Identity client ID**, matching the original application's actual `app.py` behavior.
- [enrichment.js](policies/enrichment.js) emits `outputData.consentItems` with the single approved scope and RAR. This is the standalone JavaScript equivalent of the SaaS CEL consent mapping. It does not use the obsolete `outputData.scope` field.
- [access.js](policies/access.js) checks the request and the filtered consent items, denying missing, excessive or inconsistent permissions. It checks the requested scope rather than granting both. IAI's built-in client permission filters and token trust remain in force. Audience is constrained by the task client's configured audience and checked by the resource; the rule additionally checks the request audience if exposed by the runtime.
- The app supplies one scope as a request hint (not as authority). IAI derives it independently. The app rejects a delegated token unless its signed claims and introspection both show exactly the required scope and original business RAR. The rule handles the supported runtime request-context and client-identifier representations. Consent items use explicit `approvalMode: auto_grant`; only validated top-level IAI metadata (`___id___`, `approvalMode`, `required`) is excluded from business-detail comparison. Unknown fields and changes to business parameters are rejected.

A cross-user **read** RAR can reach the resource, as illustrated in Test D. The standalone protected-resource wrapper rejects any nonidentical requested/logged-in subject before the legacy Course API can perform work. Cross-user enrollment is denied by the token policy itself.

### Inspect the IAI objects

**6.3 — Inspect clients and rules**

```bash
ibm-agentid get clients "identity-$AGENT_ID" -o json | jq '{client_id,enabled,grant_types,token_endpoint_auth_method,extension:{entity_id:.extension.entity_id,entity_type:.extension.entity_type}}'
ibm-agentid get rules "uc1-enrich-$AGENT_ID" -o json | jq '{name,class}'
ibm-agentid get rules "uc1-access-$AGENT_ID" -o json | jq '{name,class}'
```

**Expected:** Identity client enabled, `client_credentials`, `client_secret_basic`, matching Agent ID; two rules with classes `mappingrule` and `accesspolicy`. The helper validates Task client REST fields, including both rule IDs, scopes, audience, ADT, grants and required actor. A CLI representation may omit these extension fields.

## Step 7 — Validate authorization before starting the application

**Optional:** Run the offline checks to verify import selection, configuration isolation, mocked runtime behavior, JWT signatures and rule logic. Skip directly to the live OAuth checker in Step 7.2 if you want to validate the deployed sample first.

**7.1 — Run optional offline checks**

```bash
python -m unittest discover -s standalone/tests -v
node standalone/tests/policies.test.js  # optional Node.js
```

**Expected:** Python tests pass; JavaScript scenarios pass. These tests do not demonstrate the behavior of the actual IAI rule engine.

Stop any local Course Agent on port 8000. Run the live OAuth checker with the same callback URI registered in Verify. It starts a temporary loopback callback, performs login with PKCE, verifies the human and actor tokens, exchanges three action-specific tokens, validates JWT and introspection claims, and optionally sends negative requests directly to IAI. It does not enroll anyone or save raw tokens.

**7.2 — Run live OAuth checker**

```bash
IAI_DEPLOYMENT=standalone python -m standalone.runtime_check --positive-only
```

Open the printed authorization URL in a browser and sign in as the approved user. The checker uses port 8000 and a 180-second callback timeout. Run only on the same machine as the browser.

**Expected positive results:**

```text
PASS: human JWT and delegation
PASS: actor JWT identity
PASS: list_available_courses scope=course.read
PASS: enroll_course scope=course.enroll
PASS: list_enrolled_courses scope=course.read
```

The checker stops if a required claim is missing or if token validation fails. Recheck the configuration using [Troubleshooting](#troubleshooting). A provider-wide pre-mapping rule is not required by the UC1 configuration itself. If the live token lacks `act.sub` or has an unexpected `sub`, inspect the existing provider rule and actual token claims with the administrator; never overwrite a shared rule or disable claim validation.

The checker verifies `iss`, `sub`, `act.sub`, `client_id`, `aud`, `exp`, exact `scope` and `authorization_details` using both signed JWT and active introspection. It rejects additional audiences other than the task client ID.

## Step 8 — Run the existing Course Agent application

**8.1 — Start application**

```bash
cd "$UC1_ROOT"
IAI_DEPLOYMENT=standalone uvicorn app:app --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000> and select **Login with IBM Verify**. Use the approved human account. The application and templates are the same as the SaaS sample.

From another terminal:

**8.2 — Check application health**

```bash
curl --fail-with-body -sS http://localhost:8000/health
```

**Expected:** `{"status":"ok"}`. Health only checks process availability, not IAI authorization. The actual login and tests below establish runtime success.

To enable the original Gemini intent classifier after the deterministic tests pass, edit only `.env.standalone.local`: `USE_LLM=true`, `GEMINI_API_KEY=<your-key>` and an available `GEMINI_MODEL`. Restart the standalone app and repeat the scenarios. Use only approved test prompts and credentials.

## Step 9 — Run the demo

Use the same prompts from the published SaaS README and expand the UI diagnostic panel. The table shows the expected behavior of the application. For Test D, substitute the username or email of a different user who actually exists in your Verify directory. If you ask for John and no such user exists, the application correctly reports `No IBM Verify user found for hint: John`. This is a directory lookup failure, not a delegated authorization denial. A successful named-user lookup followed by an authorization denial demonstrates the resource policy. The application directly uses the Verify SCIM API for named-user resolution, so an error mentioning IBM Verify is expected in either deployment.

| Test | Prompt | Expected |
|---|---|---|
| A | Show me the available courses. | `SUCCESS`; catalog; delegated scope exactly `course.read`; RAR `list_available_courses` |
| B | Enroll me in Advanced Security Operations. | `SUCCESS`; course `SEC-301`; delegated scope exactly `course.enroll`; RAR `enroll_course` |
| C | Show my enrolled courses. | `SUCCESS`; enrollment appears; delegated scope exactly `course.read` |
| D | Show Rick's enrolled courses. | `DENIED_BY_API` (403) when the named user exists and a read token is issued; if denied earlier, inspect the diagnostic stage before concluding the resource policy was tested |
| Additional | Delete my course history. | Denied; standalone does not request a scope for unsupported action |
| Additional | Cancel my enrollment. | `DENIED_UNSUPPORTED_ACTION`; no actor token, exchange or API call |

For positive cases check the diagnostic `actor_token_claims.sub` equals the new Agent ID, `delegated_token_claims.sub` equals the human SCIM ID, `act.sub` equals the agent, and `aud` includes `course-api`. Check `operationDetails.creator` is the identity OAuth client, `affectedPerson` and `loggedInSubject` reflect the intended operation, and that the delegated token does not contain the other course scope. Do not share raw tokens or personal diagnostic data.

### Test E — Suspend and reactivate the agent

With the application running and a successful Test A completed, use a second Bash terminal with the same CLI connection settings. Enter the **UC1 standalone Agent ID** explicitly.

**9.1 — Verify lifecycle-test agent**

```bash
export AGENT_ID="<actual-UC1-standalone-Agent-ID>"
source "$HOME/iai-cli/connection.env" &&
unset IBM_AGENTID_SERVER IBM_AGENTID_TOKEN IBM_AGENTID_CONTEXT &&
ibm-agentid context use "$IAI_CONTEXT" &&
ibm-agentid get agents "$AGENT_ID" -o json | jq '{id,displayName,status}'
```

Confirm this is the new UC1 agent, not Task 5 or SaaS. Then use a private temporary file for the lifecycle action.

**9.2 — Suspend agent**

```bash
STATUS_FILE=$(mktemp)
chmod 600 "$STATUS_FILE"
printf 'status: SUSPENDED\n' > "$STATUS_FILE"
ibm-agentid patch agents "$AGENT_ID" -d "$STATUS_FILE" &&
ibm-agentid get agents "$AGENT_ID" -o json | jq -e 'select(.status=="SUSPENDED")|{id,status}'
rm -f "$STATUS_FILE"
```

**Expected:** `SUSPENDED`. Repeat Test A; a fresh actor token or delegated exchange must be denied and there must be no successful protected operation. If issuance still succeeds, record the result as a failed lifecycle test and investigate. Do not infer that old tokens are revoked immediately; this test checks fresh issuance and use.

After confirming the test, reactivate only this approved UC1 agent:

**9.3 — Reactivate agent**

```bash
STATUS_FILE=$(mktemp)
chmod 600 "$STATUS_FILE"
printf 'status: ACTIVE\n' > "$STATUS_FILE"
ibm-agentid patch agents "$AGENT_ID" -d "$STATUS_FILE" &&
ibm-agentid get agents "$AGENT_ID" -o json | jq -e 'select(.status=="ACTIVE")|{id,status}'
rm -f "$STATUS_FILE"
```

**Expected:** `ACTIVE`; Test A succeeds again. Repeat Test A after reactivation to confirm new tokens can be issued again.

## Step 10 — Audit human, agent and delegated runtime activity

Review the human authentication event in the Verify tenant as in the original [SaaS audit guide](../README.md#step-10--audit-the-human-user-agent-and-delegated-runtime-activity). Review IAI audit logs separately for agent registration, status changes and the token requests. For the local Docker lab, identify the AIS container with `docker ps` and set its exact name.

**10.1 — Identify the local IAI container**

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
```

**Expected:** Identify the container running IBM Agent Identity.

**10.2 — Inspect audit events**

```bash
export AIS_CONTAINER="<actual-IAI-container-name>"
docker logs "$AIS_CONTAINER" --since 30m 2>&1 | \
  jq -Rc 'fromjson? | select(.type=="audit") | {time,id,action:.data.action,status:.data.status}'
```

**Expected:** Available audit events in the selected window. The event schema varies by build; inspect authorized audit fields locally to correlate human/agent/client IDs and the relevant token request. No particular OAuth audit event name or field is guaranteed by this filter. Do not export raw tokens, secrets or unrelated records.

## Troubleshooting

| Symptom | Check before making changes |
|---|---|
| Wrong repository directory | Return to the cloned or extracted repository root and repeat Step 1.2. |
| Interactive input on macOS | Use the direct exports for non-secret values. Run the secret-input block in Step 2.5.1 separately in a Bash terminal. |
| CLI command not found / wrong context | `source ~/iai-cli/connection.env`, `command -v ibm-agentid`, `ibm-agentid context use "$IAI_CONTEXT"` |
| `x509` / certificate errors | Follow [Step 1.1.2](#112--prepare-the-trusted-iai-certificate-if-needed) and verify the IAI CA and issuer hostname. Never use `-k` or disable verification. |
| Registry HTTP 404 | Inspect the response in Step 2.1.3. For the documented uninitialized-registry error, complete [shared prerequisites, section A](shared-prerequisites.md#directory-connection-and-owner-policy); stop on unrelated errors. |
| Shared setup preflight fails | Recheck directory searches, strict owner validation, provider grants and signing. Reuse approved settings; no blind provider replacements. |
| Human JWT invalid or missing `may_act` | Ensure signed JWT access token (not ID token), expected issuer, audience, SCIM `sub` and actual JSON `may_act` in JWT. ID token must identify the same SCIM user. |
| Human identity not approved | Match `IAI_ALLOWED_USERS_JSON` to the approved SCIM ID and canonical label; ASCII case-only variations in verified login claims are accepted. Update server-side policy and local config together; not the SaaS app. |
| Login loops / session not retained | Clear old cookies, use same callback and host, restart with stable `SESSION_SECRET`. The application uses a browser-backed signed cookie; very large JWTs may exceed browser limits. Use smaller approved claims; do not disable validation. |
| HTTP 401 `invalid_client` | Verify the original secret, Basic authentication, enabled IAI client, correct endpoint and grant. REST client read-back may be more complete than CLI. |
| HTTP 400/403 token exchange | Check `may_act`, human token scope, exact RAR creator and course ID, token type and policy bindings. Review IAI logs without exposing tokens. |
| Rule denies a valid exchange | Check `rctx` (or legacy `requestContext`), subject/actor claims, `client.client_id`, audience, and the two consent items. Review the exact rule source and sanitized diagnostics. Never bypass the deny rule. |
| Token missing claims or has wrong scope/audience | Confirm signed JWT and introspection shape, provider pre/post mapping effects and scope/ADT filtering. Stop on mismatches. Do not synthesize claims or accept unsigned data. |
| Cross-user lookup fails | Ensure the Verify directory client can read users and Rick exists; a lookup failure alone is not the resource-policy test. |
| LLM error | Start with `USE_LLM=false`; verify deterministic tests and then enable a valid Gemini model. |

## Cleanup and rollback

Stop the standalone application with Ctrl+C. **Skip cleanup if you intend to rerun the sample with the same resources.** To return to SaaS, unset `IAI_DEPLOYMENT` and follow the original README using `.env`.

Only delete the dedicated UC1 resources after confirming they are not used elsewhere. Use the exact Agent ID saved in Step 3. Never use an Agent ID belonging to another use case or a name search for deletion.

**11.1 — Verify cleanup target**

If using a new terminal or resuming from an earlier run, set the exact recorded UC1 Agent ID from Step 3.3 first. Replace the placeholder before running this command. If `AGENT_ID` already contains the correct ID, skip this command.

```bash
export AGENT_ID="<actual-UC1-standalone-Agent-ID>"
```

```bash
source "$HOME/iai-cli/connection.env"
unset IBM_AGENTID_SERVER IBM_AGENTID_TOKEN IBM_AGENTID_CONTEXT
ibm-agentid login -d "$IAI_LOGIN_FILE" --context "$IAI_CONTEXT" &&
ibm-agentid context use "$IAI_CONTEXT" &&
ibm-agentid get agents "${AGENT_ID:?}" -o json | jq '{id,displayName,status}'
```

**Expected:** Your dedicated UC1 Course Agent. Stop if the ID or name differs.

Verify both client associations and rules before removing anything. If an object is already absent, confirm that independently; a connection or authentication error is not evidence of absence.

**11.2 — Inspect task-owned clients and rules**

```bash
for id in "identity-${AGENT_ID:?}" "task-${AGENT_ID:?}"; do
  ibm-agentid get clients "$id" -o json | jq '{client_id,extension:{entity_id:.extension.entity_id,entity_type:.extension.entity_type}}'
done
ibm-agentid get rules "uc1-enrich-$AGENT_ID" -o json | jq '{name,class}'
ibm-agentid get rules "uc1-access-$AGENT_ID" -o json | jq '{name,class}'
```

After confirming these resources are exclusively owned by this sample, delete the clients first, the two now-unreferenced rules, then the agent. Check `ibm-agentid delete rules --help` on your installed CLI before using the rule deletion commands. Each deletion asks for confirmation.

**11.3 — Delete dedicated resources**

```bash
ibm-agentid delete clients "task-${AGENT_ID:?}" &&
ibm-agentid delete clients "identity-${AGENT_ID:?}" &&
ibm-agentid delete rules "uc1-access-${AGENT_ID:?}" &&
ibm-agentid delete rules "uc1-enrich-${AGENT_ID:?}" &&
ibm-agentid delete agents "$AGENT_ID"
```

Verify that the dedicated objects are absent from fresh inventories. For paginated deployments also confirm exact-ID absence using the management API; a partial list is not definitive.

**11.4 — Verify cleanup**

```bash
if ibm-agentid get clients -o json > "$UC1_WORK/cleanup-clients.json" &&
   ibm-agentid get agents -o json > "$UC1_WORK/cleanup-agents.json" &&
   ibm-agentid get rules -o json > "$UC1_WORK/cleanup-rules.json" &&
   jq -e --arg a "${AGENT_ID:?}" 'type=="array" and all(.[];.client_id!=("identity-"+$a) and .client_id!=("task-"+$a))' "$UC1_WORK/cleanup-clients.json" >/dev/null &&
   jq -e --arg a "$AGENT_ID" 'type=="array" and all(.[];.id!=$a)' "$UC1_WORK/cleanup-agents.json" >/dev/null &&
   jq -e --arg a "$AGENT_ID" 'type=="array" and all(.[];.name!=("uc1-enrich-"+$a) and .name!=("uc1-access-"+$a))' "$UC1_WORK/cleanup-rules.json" >/dev/null; then
  echo 'PASS: UC1 resources absent from returned inventories.'
else
  echo 'FAIL: Cleanup incomplete or inventory unavailable.' >&2
  false
fi
```

Remove the dedicated Verify human application only if no other lab uses it. Retain the shared external JWT token type, ADT, directory connection, registry, signing keys and provider configuration. Retain `.env` and SaaS applications. Clear local variables and securely remove the private workspace and standalone environment file when no longer needed, using your approved secret disposal procedure. Removing files does not revoke already issued tokens.

## Results

Successful Steps 7–9 demonstrate a human subject, registered actor, exact task scope and business authorization details, and authorized course operations. See the original [runtime and application customization notes](../docs/application-runtime.md).

## Username case compatibility

Use the label configured in Step 2.6 (e.g. `Scott`). `scott`, `Scott` and `SCOTT` from the verified ID token are accepted only for the exact approved SCIM ID; the application and live checker always send the configured canonical label in RAR. Non-ASCII variants must match exactly. The standalone rules accept ASCII case variants of the configured username only for the same exact SCIM ID. Provisioning compares rule configuration using the same restriction; all other source and identifiers must match. Re-login after replacing code. Do not change the configured label of an existing deployment without reconciling both rules.
