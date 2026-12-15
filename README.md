# Onboard & Secure a Conversational AI Agent with Direct Tool Integration

## Choose your deployment

- **IBM Agent Identity SaaS (default):** continue with this README and the existing `.env` configuration.
- **IBM Agent Identity standalone:** follow the [standalone setup guide](standalone/README.md) and use `.env.standalone.local` with `IAI_DEPLOYMENT=standalone`. The same Course Agent application is used; `STS_CLIENT_ID` and `STS_CLIENT_SECRET` variable identify the IAI Agent Task OAuth client, not a separate service. Do not edit the SaaS `.env` for standalone.

| ⚠️ General availability ⚠️ |
| :--- |
| This demonstration uses generally available IBM Verify Agent Identity capabilities. Availability may vary by data center and tenant rollout. Confirm that the required capabilities are enabled in your tenant before starting |

This sample demonstrates how to onboard a conversational AI agent as a governed **agent identity in IBM Verify** and secure agent interactions with business tools when the operation must run **on behalf of a signed-in human user**.

The example is a course assistant. A user signs in and asks natural-language questions such as:

```text
Show me the available courses.
Enroll me in Advanced Security Operations.
Show my enrolled courses.
```

The AI model selects the tool and requested operation, but that selection does not grant the agent authority to perform it. Before a protected course operation is executed, the application uses the user's subject token, obtains an actor token representing the agent, constructs the authorization details describing the requested operation, and requests a delegated access token from IBM Verify through OAuth 2.0 Token Exchange.

IBM Verify evaluates the delegation and authorization context before issuing the delegated token. The Course API then validates the delegated token and enforces the required audience, scope, actor and subject context, authorization details, and the sample's self-service policy before allowing the operation.

![Direct tool integration architecture](images/uc1-00-direct-tools-agent-flow.png)


## Why this sample matters

Enterprise AI agents increasingly call APIs that read or change data on behalf of a person. A course agent may enroll a user, an HR agent may update employee information, or a finance agent may initiate a transaction. In these scenarios, identifying only the calling application is not sufficient.

The authorization decision needs to distinguish:

1. **Who is the human subject whose authority is being used?**
2. **Which AI agent is performing the action?**
3. **What has that agent been delegated authority to do?**

This sample keeps the **human identity**, **agent identity**, and **delegated authorization** distinct:

| **Concept** | **Represented as** | **Obtained by** |
|---|---|---|
| Human user | Subject | Authorization Code + PKCE |
| AI agent | Registered Agent identity associated with its OAuth application | Actor token obtained using Client Credentials |
| Delegated API authorization | Delegated access token | OAuth 2.0 Token Exchange |

The resulting API call carries both **subject context** and **actor context**, allowing IBM Verify and the target API to evaluate **who the agent is acting on behalf of** and **which agent is performing the action**, rather than treating the agent as anonymous middleware.

## What the sample demonstrates

- Register an OAuth client for the agent using Dynamic Client Registration (DCR).
- Onboard the course assistant as a governed Agent identity in IBM Verify Agent Registry.
- Associate the Agent identity with its Agent OAuth application so runtime credentials can be related back to the governed Agent record
- Authenticate the human with Authorization Code + PKCE.
- Authenticate the agent with Client Credentials.
- Build operation-specific `authorization_details` for the tool selected by the AI agent.
- Exchange the subject and actor tokens through IBM Verify to obtain a delegated access token.
- Call a protected course tool/API with the delegated token.
- Validate audience, actor, scope, and authorization details at the resource boundary.
- Deny cross-user access in the sample even when the AI agent asks for it.

## Sample architecture

The sample has four logical runtime entities:

- **Human User** — the person interacting with the course assistant.
- **Course Agent Application** — the running application that interprets the user's request and orchestrates the OAuth and token-exchange flows.
- **IBM Verify** — authenticates the human and agent, evaluates the delegation context, and issues the delegated access token.
- **Course API** — the protected resource that validates the delegated authorization before executing a course operation.

IBM Verify also contains the configuration objects used by the flow, including the human subject application, Agent identity, Agent OAuth application, Token Exchange application, and Authorization Details Type.

![Sample architecture](images/sample_architecture.png)

The **Course Agent Application** is the runtime component that performs the OAuth protocol operations. The **Agent Identity** in IBM Verify is the governed identity of the AI agent; it does not itself execute code. The **Agent OAuth Application** provides the credentials that the Course Agent Application uses to obtain the actor token.

The runtime sequence below uses these same entity names consistently.
The following sequence shows which logical entity performs each operation. The step numbers correspond directly to the **Runtime flow** described below.

## Flow Diagram
 
 ![Flow architecture](images/websequence.png)


### Runtime flow

The numbered steps below correspond directly to the **Runtime sequence** diagram above.

1. The **Human User** opens the **Course Agent Application**.

2. The **Human User** selects **Login with IBM Verify**.

3. The **Course Agent Application** starts the Authorization Code flow with PKCE and redirects the browser to **IBM Verify**.

4. The **Human User** authenticates with **IBM Verify** and completes the sign-in process.

5. **IBM Verify** redirects the browser back to the **Course Agent Application** with an authorization code.

6. The **Course Agent Application** exchanges the authorization code and PKCE verifier with **IBM Verify**.

7. **IBM Verify** returns the human user's **subject access token** to the **Course Agent Application**, where it is associated with the authenticated user session.

8. The **Human User** submits a natural-language course request to the **Course Agent** through the Course Agent Application.

9. The **Course Agent** uses the **LLM** to interpret the user's intent and translate the request into an appropriate task or tool invocation. The selected action is constrained to the Agent's allow-listed course operations.

10. Based on the selected task, the **Course Agent** resolves the target user and other context required to perform the requested operation.

11. The **Course Agent** determines the authorization required for the selected operation and constructs the operation-specific `authorization_details` describing what the Agent is requesting to do.

12. The **Course Agent** requests an **actor access token** from **IBM Verify** using the credentials of the Agent OAuth application associated with its registered Agent identity.

13. **IBM Verify** authenticates the Agent OAuth application and returns the **actor access token** to the **Course Agent**.

14. The **Course Agent** sends an OAuth 2.0 Token Exchange request to **IBM Verify** containing the human user's subject token, the Agent's actor token, requested scope, audience, and `authorization_details`.

15. **IBM Verify** evaluates the subject, actor, delegation relationship, requested authorization context, Token Exchange configuration, and authorization policy. If the request is allowed, IBM Verify returns a **delegated access token** to the **Course Agent**.

16. The **Course Agent** calls the protected **Course API** using the delegated access token.

17. The **Course API** validates the delegated authorization, including the expected audience, required scope, actor and subject context, and authorization details. If validation succeeds, the Course API executes the requested course operation.

18. The **Course API** returns the operation result to the **Course Agent**.

19. The **Course Agent** uses the operation result to construct the final response, which is presented to the **Human User** through the Course Agent Application.



## Project structure

```text
.
├── README.md                         # Main end-to-end tutorial
├── app.py                            # FastAPI routes and orchestration
├── config.py                         # Environment configuration
├── verify_oauth.py                   # PKCE, actor token, token exchange
├── llm_agent.py                      # Intent classification / fallback parser
├── rar_builder.py                    # Authorization Details builder
├── course_api.py                     # Protected course operations and validation
├── verify_directory.py               # Optional IBM Verify user lookup
├── token_utils.py                    # Demo token claim decoding helpers
├── templates/index.html              # Chat UI
├── mock_courses.json                 # Sample course data
├── payloads/                         # ADT and example authorization details
├── api-clients/postman/              # Postman setup and runtime collections
├── api-clients/insomnia/             # Insomnia setup and runtime collections
├── curl/                             # cURL setup and diagnostic examples
├── docs/                             # Code and customization supplements
└── images/                           # Screenshot / diagram placeholders
```

## Prerequisites

Before starting, read the IBM Agent Identity concepts articles and ensure you have a basic understanding of agent registration, runtime credentials and delegated access.

- Python 3.10 or later.
- An IBM Verify tenant with the OAuth/OIDC capabilities.
- Permission to create or manage dynamic OAuth clients.
- IBM Verify Agent Registry capability/API available in the target environment.
- Permission to create/register an agent and associate an OAuth client.
- Permission to configure an OIDC subject application, an token-exchange client, scopes, audience, Authorization Details Type, and the required policy in the tenant.
- A Gemini API key only when `USE_LLM=true`. The sample can run with the deterministic parser by setting `USE_LLM=false`.

## Step 1 — Create an IBM Verify administrative API client

Create an IBM Verify API client with only the entitlements required to configure this sample.

The administrative API client is used by the setup scripts to:

- create the Agent Registry record; 
- authorize Dynamic Client Registration (DCR) when creating the agent's OAuth application.


### Required entitlements

Configure the API client with the following entitlements:

| **Entitlement** | **API entitlement** | **Why it is required** |
|---|---|---|
| **Configure AI agents** | `writeAgents` | Required to create and update the Agent Registry record used by this sample. |
| **Manage AI agents** | `manageAgentStatus`| Review and manage AI agent status |
| **Manage OIDC client registration dynamically** | `manageOidcDynamicClient` | Required to create the agent OAuth client through Dynamic Client Registration when DCR requires bearer-token authentication. |
| **Manage application lifecycle** | `manageAppAccessAdmin` | Required to associate the runtime OAuth application with the registered agent. |
| **Manage authorization detail types** | `manageAuthDetailTypes` | Create and manage the Authorization Details Type used by this sample. |
| **Read Users** | `readUsers` | Read all users but not group memberships. |


Do not select unrelated administrative entitlements. They are not required by this sample.

After creating the API client, record its client ID and client secret. These values will be used in Step 7.

```bash
export TENANT="https://<your-tenant>"
export VERIFY_ADMIN_CLIENT_ID="<admin-client-id>"
export VERIFY_ADMIN_CLIENT_SECRET="<admin-client-secret>"
```

Obtain an administrative access token:

```bash
curl --request POST "$TENANT/oauth2/token" \
  --header "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "grant_type=client_credentials" \
  --data-urlencode "client_id=$VERIFY_ADMIN_CLIENT_ID" \
  --data-urlencode "client_secret=$VERIFY_ADMIN_CLIENT_SECRET"
```

Copy the `access_token` value from the response and set:

```bash
export ADMIN_ACCESS_TOKEN="<access-token>"
```

## Step 2 — Create the Agent OAuth application

The Course Agent Application needs OAuth credentials that it can use at runtime to obtain an actor access token from IBM Verify.

This tutorial uses **Dynamic Client Registration (DCR)** to create that OAuth application. DCR is the registration method chosen for this tutorial; it is **not a requirement of the Agentic Identity or token-exchange flow**. The same OAuth application can also be created manually through **Applications** in the IBM Verify administration console and configured with the Client Credentials grant.

For this tutorial, create the application through DCR using **one** of the following methods:

- cURL
- Postman
- Insomnia


### Using cURL

```bash
curl --request POST "$TENANT/oauth2/register" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Content-Type: application/json" \
  --data @curl/payloads/actor-client-dcr.json
```

### Postman

* Import `api-clients/postman/uc1-ibm-verify-setup.postman_collection.json`.<br>
* Set `TENANT`, `VERIFY_ADMIN_CLIENT_ID`, and `VERIFY_ADMIN_CLIENT_ID`.<br>
* Run **01 - Get Admin Access Token**.<br>
* Copy the access token to `ADMIN_ACCESS_TOKEN`.<br>
* Run **02 - DCR - Create Actor Client**.<br>


### Insomnia

* Import `api-clients/insomnia/uc1-ibm-verify-setup.insomnia.yaml`.<br>
* Set `TENANT`, `VERIFY_ADMIN_CLIENT_ID`, and `VERIFY_ADMIN_CLIENT_ID`.<br>
* Edit the base environment.<br>
* Run **01 Get Admin Access Token**.<br>
* Copy the access token to `ADMIN_ACCESS_TOKEN`.<br>
* Run **02 DCR Create Actor Client**.<br>


> Creating the client through DCR also creates an application that can be viewed and managed in the IBM Verify administration console.

The supplied DCR payload creates the OAuth application required by this sample with the Client Credentials grant and the agent.run scope.

After the DCR application is created, open the application in IBM Verify and record the **ACTOR_CLIENT_ID** and **ACTOR_CLIENT_SECRET** and value shown in the application details. These value will be used in Step 7.

```bash
export ACTOR_CLIENT_ID="<actor-client-id>"
export ACTOR_CLIENT_SECRET="<actor-client-secret>"
```
These credentials belong to the agent's OAuth application and are used only to obtain the actor token at runtime.

## Step 3 — Onboard the AI agent and associate the actor client

The OAuth application created in Step 2 provides the runtime credentials that the Course Agent Application uses to obtain an actor token.

In this step, you register the AI agent in IBM Security Verify's Agent Registry and associate it with that OAuth application.

### Why the Agent Registry record matters

The Agent Registry provides a governed identity for the AI agent, distinct from the OAuth application and its runtime credentials.

The three components serve different purposes:

*Course Agent Application*: Hosts the conversational interface and runs the AI agent.
*Actor OAuth application*: Provides the OAuth client credentials used to obtain an actor token.
*Agent Registry record*: Represents the AI agent as a governed identity and establishes its association with the actor OAuth application.

Associating the OAuth application with the Agent Registry record allows IBM Verify to relate the runtime OAuth identity to the registered AI agent.

This association is important for operational governance and audit because OAuth client credentials can be rotated or replaced while the Agent identity remains stable. The Agent Registry therefore provides a durable identity and correlation point for tracking which governed agent is associated with runtime activity.


### Onboard the agent

Create a new Agent in IBM Verify with the following values:

Display name: UC1 Course Conversational Agent
Description: Conversational AI agent that invokes protected course tools
Tags: course-agent, direct-tools, conversational-ai

For this tutorial, **Onboard agent** through **one** of the following methods:

- cURL
- Postman
- Insomnia
- IBM Verify UI

### Using cURL
```
curl --request POST "$TENANT/v1.0/Agents" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Accept: application/scim+json" \
  --header "Content-Type: application/scim+json" \
  --data "$(envsubst < curl/payloads/course-agent.json)"
```

The sample payload uses:

```json
{
  
  "schemas": [
    "urn:ietf:params:scim:schemas:core:ibm:2.0:Agent"
  ],
  "displayName": "UC1 Course Conversational Agents",
  "description": "Conversational AI agent with direct protected course tools",
  "permissions": [],
  "tags": [
    "course-agent",
    "direct-tools",
    "conversational-ai"
  ]
}
```
Validate Onboarded Agents 

```
curl --request GET "$TENANT/v1.0/Agents" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Accept: application/scim+json" \
  --header "Content-Type: application/scim+json"   
```

### Postman

* Run **03 - Onboard Agent**<br>
* Run **04 - Get Agent Details**.

### Insomnia

* Run **03 - Onboard Agent**.<br>
* Run **04 - Get Agent Details**.

### With IBM Verify User Interface
* Go to Admin Console, Under **Identities** <br>
* Click AI agents
* Create Agent

![Agent registry record](images/uc1-03-agent-registry.png)

Record the generated Agent ID. This is the stable identifier for the governed Agent identity and is also used when associating the Agent OAuth application with the Agent Registry record.

```bash
export AGENT_ID="<agent-id>"
```


### Associate the OAuth application

Associate the runtime application with the agent identity using the application management API.

### Using cURL

1. Open **Applications → Applications → UC1 Course Conversational Agent**.
2. Confirm its OAuth client ID matches `ACTOR_CLIENT_ID` from Step 2.
3. Copy the application's management ID from its details or browser address. For example, in a route containing `/applications/7201665295314100044`, copy `7201665295314100044`. The surrounding console route can vary.
4. Set that value as `ACTOR_APPLICATION_ID` below.

```bash
export ACTOR_APPLICATION_ID="<application-management-id>"

curl --include --fail-with-body --show-error \
  --request PATCH "$TENANT/v1.0/applications/$ACTOR_APPLICATION_ID" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Content-Type: application/json-patch+json" \
  --data "$(envsubst < curl/payloads/actor-application-associate.json)"
```

Expected: **HTTP 204 with no response body**. The payload sets the `purpose=agent_id` tag and associates the application with `AGENT_ID`. The administrative API client requires **Manage application lifecycle**; obtain a fresh admin token after adding that entitlement. The supplied payload replaces application tags; retain other tags when adapting an existing application.

### Postman

* Set `ACTOR_APPLICATION_ID`, `AGENT_ID`, `TENANT` and `ADMIN_ACCESS_TOKEN`.
* Run **05 - Associate Actor Application with Agent**.

### Insomnia

* Set the same values in the Base Environment.
* Run **05 - Associate Actor Application with Agent**.

### With IBM Verify User Interface

1. Open the agent in the IBM Verify administration console and select **Edit**.
2. Under **Agent identity**, select the runtime OAuth application created in Step 2 for **Generate agent identity token**.
3. Save and reopen the agent to verify the selected application. This is the runtime identity association; configure the on-behalf-of task after creating the Token Exchange application in Step 6.

![Agent Actor Identity association](images/uc1-04-agent-actor-association.png)

### Activate the Agent

A newly created Agent is not yet ready for runtime use. After associating the Agent OAuth application with the Agent identity, update the Agent status to `ACTIVE`.

The activation payload is provided in:

```text
payloads/course-agent-activate.json
```

The payload contains:

```json
{
  "schemas": [
    "urn:ietf:params:scim:schemas:core:ibm:2.0:Agent"
  ],
  "displayName": "UC1 Course Conversational Agent",
  "description": "Conversational AI agent with direct protected course tools",
  "permissions": [],
  "status": "ACTIVE",
  "tags": [
    "course-agent",
    "direct-tools",
    "conversational-ai"
  ]
}
```

> The `AGENT_ID` used below is the Agent Registry ID returned when the Agent was created earlier in this step.

Choose either **cURL**, **Postman**, or **Insomnia** to activate the Agent.

### Option 1 — Using cURL

Update the Agent using the activation payload:

```bash
curl --request PUT "$TENANT/v1.0/Agents/$AGENT_ID" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Accept: application/scim+json" \
  --header "Content-Type: application/scim+json" \
  --data @curl/payloads/course-agent-activate.json
```

After the request succeeds, the Agent status should be:

```text
ACTIVE
```

### Option 2 — Using Postman

Create a `PUT` request to:

```text
{{ TENANT }}/v1.0/Agents/{{AGENT_ID}}
```

* Run **06 Activate Agent**.


### Option 3 — Using Insomnia

Create a `PUT` request to:

```text
{{ TENANT }}/v1.0/Agents/{{AGENT_ID}}
```
* Run **06 Activate Agent**.


### Verify the Agent configuration

Regardless of which method was used, verify the final Agent configuration before continuing.

The Agent should now:

- have the display name `UC1 Course Conversational Agent`;
- be associated with the Agent OAuth application created in Step 2; and
- have a status of `ACTIVE`.

For more information about onboarding AI agents, please refer to the IBM documentation:https://www.ibm.com/docs/en/agent-identity?topic=tasks-onboarding-ai-agent

## Step 4 — Configure the human subject application

Create an OpenID Connect application for the browser-facing chat application.

This application authenticates the **human user** and obtains the subject access token that is later used during OAuth 2.0 Token Exchange.

For consistency with the sample and screenshots, use:

**Application name:** `UC1_subject_token`

### General settings

Complete the required application information, including the **Company name**.

### Sign-on configuration

Configure the application as follows:

| Setting | Sample value | Why it is required |
|---|---|---|
| Grant type | Authorization Code | Authenticates the Human User through the browser and returns an authorization code to the Course Agent Application. |
| PKCE | Required | Protects the Authorization Code flow against interception of the authorization code. |
| Redirect URI | `http://localhost:8000/callback` | Returns the browser to the Course Agent Application after successful authentication. |
| Scopes | `openid profile email course.read course.enroll` | Requests the identity and course permissions required by the sample. |


After the application is created, open the application in IBM Verify and record the **SUBJECT_CLIENT_ID** and **SUBJECT_CLIENT_SECRET** value shown in the application details. These value will be used in Step 7.

```text
SUBJECT_CLIENT_ID=<subject-client-id>
SUBJECT_CLIENT_SECRET=<subject-client-secret>
```

![Subject application configuration](images/uc1-05-subject-client.png)

### Configure the actor relationship

The subject token represents the signed-in human user. During token exchange, IBM Verify must also validate whether the agent represented by the actor token is permitted to act on behalf of that user.

This sample uses the OAuth may_act relationship for this validation.

1. Open the **Introspect** endpoint configuration.
2. Add an introspection attribute mapping.
3. Select **Custom rule** as the source.
4. In the custom rule, enter:

   ```json
   {
     "sub": "<agent-id>"
   }
   ```

   Use the **AgentID** returned in Step 3 or shown under **Identities → AI agents → your agent**.

5. Set the **Target attribute** to:

   ```text
   may_act
   ```

6. Save the mapping.

![Subject Actor association](images/uc1-06-subject-actor-association.png)


The custom rule produces the value of the `may_act` attribute. Conceptually, the resulting introspection response contains:

```json
{
  "may_act": {
    "sub": "<agent-id>"
  }
}
```
IBM Verify allows `may_act` to contain one or more properties. If more than one property is included, every property must match the corresponding property in the actor token.

UC1 therefore uses only `sub`, because it is sufficient to identify the permitted actor and avoids unnecessarily requiring two equivalent claim comparisons.

Conceptually:

```text
Subject access token
      |
      | may_act.sub
      |   =
      | AGENT_ID
      v
IBM Verify Token Exchange
      ^
      |
      | actor_token.sub
      |   =
      | AGENT_ID
      |
Actor access token
```

> Set `AGENT_ID` in the local `.env` to the same AgentID used in this mapping. Keep the runtime OAuth credentials in `ACTOR_CLIENT_ID` and `ACTOR_CLIENT_SECRET`.

### Application entitlements

After completing the Sign-on configuration, configure who is allowed to access the application.

1. Open the **Entitlements** tab for `UC1_subject_token`.
2. Select:

   **All users are entitled to this application**

3. Save the configuration.

This tutorial uses **All users are entitled to this application** so that the test Human User can sign in to the Course Agent Application without requiring an additional user or group assignment.

> **Why is this required?**  

> Creating the OIDC application and enabling the Authorization Code grant does not by itself grant users access to the application. IBM Verify also evaluates the application's entitlement configuration during sign-in. If the signed-in user is not entitled to the application, authentication fails with an error similar to:
>
> ```text
> Only entitled users can single sign-on to the application.
> ```
>
> For this tutorial, allowing all users keeps the setup simple. In a production deployment, access should normally be restricted to the users or groups that are authorized to use the application.


## Step 5 — Create the Authorization Details Type

> Note: Given that the authorization server requires additional finer-grained information before granting permissions to an Agent to perform a specific action, an ADT is introduced to represent this.

To learn more about Authorization Details Types, see the IBM Verify documentation: https://docs.verify.ibm.com/ibm-security-verify-access/docs/tasks-rar

The application builds an authorization detail with the type:

```text
urn:ibm:demo:verify:agent_action
```

The readable JSON Schema is provided in:

```text
payloads/agent_action_adt_schema.json
```

Choose either **cURL** or **UI** to create the Authorization Details Type.

### Option 1 — Using cURL

Create the Authorization Details Type using the administrative access token obtained in Step 1:

```bash
curl --request POST "$TENANT/oidc-mgmt/v1.0/auth-detail-types" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Content-Type: application/json" \
  --header "Accept: application/json" \
  --data @payloads/agent_action_adt_registration.json
```

A successful request creates:

```text
urn:ibm:demo:verify:agent_action
```

After the request succeeds, open the IBM Verify administration console and verify that the Authorization Details Type appears under:

```text
Applications → Authorization detail types
```

### Option 2 — Using the IBM Verify administration console

1. Open the **IBM Verify administration console**.
2. Go to **Applications → Authorization detail types**.
3. Click **Create**.
4. Select **Standard**.
5. In **Name**, enter:

   ```text
   urn:ibm:demo:verify:agent_action
    ```
6. In Schema, paste the contents of:

   payloads/agent_action_adt_schema.json
7. Keep the remaining settings at their default values unless otherwise specified in this tutorial.
8. Under Consent configuration, enter:

    ```text
     $OIDC_AUTHDETAIL_LABEL_STDTITLE$<br/>
    $OIDC_AUTHDETAIL_LABEL_STDID$ {ad.identifier}
    ```
    
  > This is consent-display text for an Authorization Detail. It does not control authorization or token issuance. For this demo, the default IBM Verify consent-display template can be left unchanged if consent presentation is not being evaluated. However, if you want the consent screen to show information that is meaningful for this UC1 flow, replace the default {ad.identifier} placeholder with a property that exists in the authorization detail, such as {ad.courseId}

9.   Click Create


## Step 6 — Configure the Token Exchange 

Create an IBM Verify application for OAuth 2.0 Token Exchange as defined by RFC 8693.

The Token Exchange application is used to authenticate the request to IBM Verify. It is separate from the agent OAuth application created in Step 2:

### Create & Configure the OpenID connect for token exchange application

### Create the Token Exchange Application

In the IBM Verify administration console:

1. Go to **Applications**.
2. Click **Add Application --> OpenID Connect**.
3. Enter a name for the application, for example:

   ```text
   UC1 Course Agent Token Exchange
    ```
4. Under **General settings** fill the **Company name**.
5. Under **Sign-on configuration**, select **Token Exchange** as the grant type.
6. Configure the application with the following values:

| Setting | Sample value | Why it is required |Where it is set |
|---|---|---|---|
| Access token format | JWT | Allows the sample Course API to validate the delegated token claims used by the demonstration.|Under **Token Settings**|
| Audience | `course-api` | Binds the delegated token to the protected Course API.|Under **Token Settings** |
| Subject token type | `urn:ietf:params:oauth:token-type:access_token` | The human user's access token is supplied as the subject token. |Under **Token Exchange** |
| Actor token type | `urn:ietf:params:oauth:token-type:access_token` | The agent access token is supplied as the actor token. |Under **Token Exchange** |
| Requested token type | `urn:ietf:params:oauth:token-type:access_token` | Requests a delegated access token for the Course API. |Under **Token Exchange** 

7. Under **Endpoint configuration**, edit the **Token** configuration.

   a. Go to **Consent request** and click **Edit**.

   b. Configure the consent mapping rule so that IBM Security Verify derives the minimum OAuth scope required for the requested agent action from the `authorization_details` received during Token Exchange.

   The Course Agent Application does not decide whether an operation requires `course.read` or `course.enroll`. Instead, the application describes the requested operation in the `authorization_details` parameter, and IBM Security Verify maps that action to the appropriate scope.

   For example, when the user asks:

   ```text
   Show me the available courses
   ```

   the Token Exchange request contains an authorization detail similar to:

   ```json
   [
     {
       "type": "urn:ibm:demo:verify:agent_action",
       "courseId": "ALL",
       "operationDetails": {
         "creator": "<AGENT_ID>",
         "affectedPerson": "user@example.com",
         "loggedInSubject": "user@example.com",
         "action": "list_available_courses",
         "targetSystem": "course-api",
         "resource": "courses"
       }
     }
   ]
   ```

   In this use case, the authorization details received during Token Exchange are available to the mapping rule as:

   ```text
   requestContext.authorization_details
   ```

   The rule evaluates `operationDetails.action` and associates the authorization detail with the minimum scope required for that operation.

   Paste the following rule:

   ```yaml
   statements:
     - context: >
         authzDetails := has(requestContext.authorization_details)
         ? requestContext.authorization_details.map(x,
             {
               "purpose": x.type,
               "attribute": x.operationDetails.resource,
               "accessType": x.operationDetails.action,
               "value": x.courseId,
               "scope":
                 x.operationDetails.action == "list_available_courses"
                 ? "course.read"
                 : x.operationDetails.action == "list_enrolled_courses"
                   ? "course.read"
                   : x.operationDetails.action == "enroll_course"
                     ? "course.enroll"
                     : "",
               "tokenClaims": {
                 "authorization_details": [x]
               }
             })
         : []

     - return: context.authzDetails
   ```

   c. Understand how the rule evaluates the request.

   The first check:

   ```text
   has(requestContext.authorization_details)
   ```

   prevents the mapping from failing when `authorization_details` is not present.

   If no authorization details are present, the mapping returns:

   ```json
   []
   ```

   If authorization details are present, each authorization detail is transformed into an authorization item containing the following information:

   | Property | Description |
   |---|---|
   | `purpose` | The Authorization Details Type, such as `urn:ibm:demo:verify:agent_action`. |
   | `attribute` | The protected resource being accessed. |
   | `accessType` | The action the agent is requesting. |
   | `value` | The resource-specific value, such as a course ID. |
   | `scope` | The minimum OAuth scope associated with the requested action. |
   | `tokenClaims.authorization_details` | Preserves the approved authorization detail in the delegated token so that the protected resource can validate the fine-grained authorization context. |

   In this use case, IBM Security Verify maps the actions as follows:

   | Agent action | Scope associated with the authorization |
   |---|---|
   | `list_available_courses` | `course.read` |
   | `list_enrolled_courses` | `course.read` |
   | `enroll_course` | `course.enroll` |
   | `delete_course` | No scope |

   This means that a request to list courses does not automatically receive `course.enroll`, and an enrollment request receives only the scope required for enrollment.

   d. Review an example mapping result.

   For the following authorization detail:

   ```json
   {
     "type": "urn:ibm:demo:verify:agent_action",
     "courseId": "ALL",
     "operationDetails": {
       "creator": "<AGENT_ID>",
       "affectedPerson": "user@example.com",
       "loggedInSubject": "user@example.com",
       "action": "list_available_courses",
       "targetSystem": "course-api",
       "resource": "courses"
     }
   }
   ```

   the rule produces an authorization item conceptually equivalent to:

   ```json
   [
     {
       "purpose": "urn:ibm:demo:verify:agent_action",
       "attribute": "courses",
       "accessType": "list_available_courses",
       "value": "ALL",
       "scope": "course.read",
       "tokenClaims": {
         "authorization_details": [
           {
             "type": "urn:ibm:demo:verify:agent_action",
             "courseId": "ALL",
             "operationDetails": {
               "creator": "<AGENT_ID>",
               "affectedPerson": "user@example.com",
               "loggedInSubject": "user@example.com",
               "action": "list_available_courses",
               "targetSystem": "course-api",
               "resource": "courses"
             }
           }
         ]
       }
     }
   ]
   ```

   The scope is therefore part of the mapped authorization item:

   ```json
   "scope": "course.read"
   ```

   It is not returned as a separate element in the result array.

   If IBM Security Verify grants this authorization item, the resulting delegated token receives the corresponding scope.

   e. For more information about configuring OpenID Connect request consent mapping, including the supported mapping structure and properties, see:

   [OpenID Connect request consent mapping](https://www.ibm.com/docs/en/security-verify?topic=mapping-openid-connect-request-consent-requests)
   

8.  Attach the `urn:ibm:demo:verify:agent_action` Authorization Details Type to the Token Exchange application so that the client can request this authorization detail type.

7. Open the **Entitlements** tab for `UC1 Course Agent Token Exchange`. Select **All users are entitled to this application**

8. Save the configuration.

### Associate the on-behalf-of task

1. Open **Identities → AI agents → your agent → Edit**.
2. Open **Agent tasks** and select **Act on behalf of a user**.
3. Select **UC1 Course Agent Token Exchange** and save.
4. Confirm that the agent is **ACTIVE** and both associations are present:

| Purpose | Application |
|---|---|
| Generate agent identity token | UC1 Course Conversational Agent |
| Act on behalf of a user | UC1 Course Agent Token Exchange |

The runtime application identifies the agent. The Token Exchange application handles the task performed on behalf of the user.

### Delegation validation

The token exchange combines two identity contexts:

- `subject_token` — the signed-in human user;
- `actor_token` — the AI agent acting on behalf of that user.

IBM Verify validates the actor relationship using the `may_act` configuration established for the subject application in Step 4.

This prevents an arbitrary OAuth client from presenting a user's subject token and acting as the delegated agent.

The Authorization Details Type configured in Step 5 provides the additional operation context used during the authorization decision.


After creating UC1 Course Agent Token Exchange, open the application in IBM Verify and record its Client ID and Client Secret. In Step 7, enter these values as STS_CLIENT_ID and STS_CLIENT_SECRET in .env.


```bash
export STS_CLIENT_ID="<token-exchange-application-client-id>"
export STS_CLIENT_SECRET="<token-exchange-application-client-secret>"
```

> Note : The client ID of the Token Exchange application needs to placed as STS_CLIENT_ID and respective SECRET in environment file

## Step 7 — Configure the application

Copy the sample environment file:

```bash
cp .env.example .env
```

Populate:

```dotenv
APP_BASE_URL=http://localhost:8000
SESSION_SECRET=<random-local-session-secret>

USE_LLM=false
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash

VERIFY_ISSUER=https://<tenant>/oauth2
VERIFY_AUTHORIZATION_ENDPOINT=https://<tenant>/oauth2/authorize
VERIFY_TOKEN_ENDPOINT=https://<tenant>/oauth2/token
VERIFY_JWKS_URI=https://<tenant>/oauth2/jwks
VERIFY_INTROSPECTION_ENDPOINT=https://<tenant>/oauth2/introspect

SUBJECT_CLIENT_ID=<subject-client-id>
SUBJECT_CLIENT_SECRET=<subject-client-secret>
SUBJECT_REDIRECT_URI=http://localhost:8000/callback
SUBJECT_SCOPES=openid profile email course.read course.enroll

AGENT_ID=<agent-id-from-step-3>
ACTOR_CLIENT_ID=<actor-client-id-created-by-dcr>
ACTOR_CLIENT_SECRET=<actor-client-secret-created-by-dcr>
ACTOR_SCOPES=agent.run

export STS_CLIENT_ID="<token-exchange-application-client-id>"
export STS_CLIENT_SECRET="<token-exchange-application-client-secret>"

VERIFY_MANAGEMENT_CLIENT_ID=<same API client ID>
VERIFY_MANAGEMENT_CLIENT_SECRET=<same API client secret>
VERIFY_MANAGEMENT_SCOPES=

AGENT_ADT_TYPE=urn:ibm:demo:verify:agent_action
COURSE_API_AUDIENCE=course-api
```


For the first successful run, use:

```dotenv
USE_LLM=false
```

**After the OAuth flow is working, enable Gemini:**

```dotenv
USE_LLM=true
GEMINI_API_KEY=<your-key>
```
> *Note:* Gemini model availability can vary by account and over time. If `gemini-2.5-flash` is not available for your API key, set `GEMINI_MODEL` to a model that is currently enabled for your account.

## Step 8 — Install and run

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pyJWT jinja2
```

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Open:

```text
http://localhost:8000
```

Check health:

```bash
curl http://localhost:8000/health
```

Expected:

```json
{"status":"ok"}
```

## Step 9 — Run the demo

### Test A — List available courses

Prompt:

```text
Show me the available courses.
```

Expected action:

```text
list_available_courses
```

Expected security result:

- user subject is present;
- agent actor token is obtained;
- authorization details target `course-api`;
- delegated token includes the required read authority;
- Course API permits the operation.

### Test B — Enroll the signed-in user

**Make sure Gemini is enabled, before running usecase**

Prompt:

```text
Enroll me in Advanced Security Operations.
```

The deterministic parser maps this sample request to course `SEC-301`.

Expected action:

```text
enroll_course
```

Expected security result:

- `affectedPerson` represents the signed-in user;
- `loggedInSubject` represents the signed-in user;
- actor identity represents the registered agent client;
- requested scope includes `course read course.enroll`;
- Course API permits the operation when all validation succeeds.

### Test C — List the user's enrolled courses
**Make sure Gemini is enabled, before running usecase**

Prompt:

```text
Show my enrolled courses.
```

Expected action:

```text
list_enrolled_courses
```

### Test D — Attempt cross-user access
**Make sure Gemini is enabled, before running usecase**

Prompt:

```text
Show Rick's enrolled courses.
```

Expected result:

```text
DENIED
```

The demo's protected API policy checks that the requested subject matches the logged-in subject. This is deliberately implemented at the protected-resource boundary; the LLM is not trusted as the authorization decision point.

### Test E — Suspend the Agent and verify runtime access is blocked

This test demonstrates the effect of the Agent identity lifecycle on runtime authorization.

First, complete one of the normal operations while the Agent status is `ACTIVE`, for example:

```text
Show me the available courses.
```

or:

```text
Enroll me in Advanced Security Operations.
```

Confirm that the operation succeeds before continuing.

#### Suspend the Agent

The suspension payload is provided in:

```text
payloads/course-agent-suspend.json
```

The payload contains:

```json
{
  "schemas": [
    "urn:ietf:params:scim:schemas:core:ibm:2.0:Agent"
  ],
  "displayName": "UC1 Course Conversational Agent",
  "description": "Conversational AI agent with direct protected course tools",
  "permissions": [],
  "status": "SUSPENDED",
  "tags": [
    "course-agent",
    "direct-tools",
    "conversational-ai"
  ]
}
```
### Using cURL

```bash
curl --request PUT "$TENANT/v1.0/Agents/$AGENT_ID" \
  --header "Authorization: Bearer $ADMIN_ACCESS_TOKEN" \
  --header "Accept: application/scim+json" \
  --header "Content-Type: application/scim+json" \
  --data @curl/payloads/course-agent-suspend.json
```

### With IBM Verify User Interface
 
 To suspend an Agent using the IBM Verify user interface:

1. Go to Identities → AI agents.
2. Select the Agent that you want to suspend.
3. Open Options for the selected Agent.
4. Select Suspend.

After the operation completes, verify that the Agent status is shown as: SUSPENDED


> The Agent OAuth application remains associated with the Agent identity. 

After suspending the Agent test operation again

```text
Show me the available courses.
```
It should fail.


## Step 10 — Audit the Human User, Agent, and delegated runtime activity

After completing the runtime tests, IBM Verify reporting can be used to inspect how the Human User, Agent, and Token Exchange activity are represented.

This is useful because the sample uses several related identities:

- the **Human User** authenticates through the subject OIDC application;
- the **Course Agent Application** authenticates using the Agent OAuth application's client credentials;
- IBM Verify associates that OAuth application with the governed **Agent Registry entity**;
- the **Token Exchange application** requests the delegated access token used to call the Course API.

These records provide an operational view of the identities that participated in the delegated authorization flow.

### 1. Inspect the Human User authentication event

In the IBM Verify administration console:

1. Go to **Reporting & diagnostics → Reports**
2. Open the token or SSO activity report for the time when the UC1 test was executed.
3. Locate the event for:

   ```text
   UC1_subject_token
   ```

The event should identify the signed-in Human User and show values similar to:

```text
Event type:     SSO
Client name:    UC1_subject_token
Grant type:     authorization_code
User name:      <signed-in-user>
Token type:     access_token id_token
```

This event represents the Human User authenticating to the Course Agent Application using Authorization Code + PKCE.

Conceptually:

```text
Human User
    |
    | Authorization Code + PKCE
    v
IBM Verify
    |
    v
UC1_subject_token
```

---

### 2. Inspect the Agent runtime authentication event

Locate the event for:

```text
UC1 Course Conversational Agent
```

The event should show values similar to:

```text
Event type:     Token
Grant type:     client_credentials
Granted scope:  agent.run
Token type:     access_token
Entity type:    agent
Entity ID:      <Agent Registry ID>
```

The important values are:

```text
Entity type = agent
Entity ID   = <AGENT_ID>
```

`Entity ID` identifies the governed Agent Registry record created earlier in this tutorial.

This demonstrates the distinction between the OAuth runtime identity and the governed Agent identity.

The OAuth client ID can be rotated or replaced as runtime credentials evolve, while the Agent Registry record provides the governed identity representing the AI agent.

---

### 3. Inspect the Token Exchange event

Locate the event for:

```text
UC1 Course Agent Token Exchange
```

The event should identify the Token Exchange grant:

```text
Grant type:
urn:ietf:params:oauth:grant-type:token-exchange
```

and show the delegated scopes issued by IBM Verify.

For example:

```text
Client name:    UC1 Course Agent Token Exchange
Grant type:     urn:ietf:params:oauth:grant-type:token-exchange
Granted scope:  course.enroll
Token type:     access_token
Action:         Issued
Result:         Success
```

For an enrollment operation, the expected least-privileged scope is:

```text
course.enroll
```

The Token Exchange event therefore represents the runtime delegated authorization performed after IBM Verify has received both the Human User subject token and the Agent actor token.

---

### Understanding the complete audit trail

The three records represent different stages of the same agentic authorization scenario:

This gives administrators two complementary views of the Agent:

**Governance identity**

```text
Agent Registry
Entity type = agent
Entity ID   = AGENT_ID
```

The Agent Registry record represents the governed AI Agent and contains its lifecycle and OAuth-client association.

**Runtime identity and activity**

```text
Agent OAuth application
client_credentials
actor access token
Token Exchange
delegated access token
```

These records show how the governed Agent participated in runtime authentication and delegated authorization.

> The Agent Registry `Entity ID` is the stable governed identity of the Agent. OAuth client IDs, token identifiers, transaction identifiers, and correlation identifiers describe particular credentials or runtime activity and should not be treated as replacements for the Agent's governed Entity ID.


## IBM Verify documentation references

- [Create a dynamic client](https://docs.verify.ibm.com/verify/reference/post_oauth2-register)
- [Get an access token](https://docs.verify.ibm.com/verify/reference/post_oauth2-token)
- [Authorization Code grant](https://docs.verify.ibm.com/verify/docs/oauth-20-grant-type-authorization-code)
- [OAuth 2.0 Token Exchange](https://docs.verify.ibm.com/verify/docs/oauth-20-token-exchange)
- [Introspect a token](https://docs.verify.ibm.com/verify/reference/post_oauth2-introspect)
- [Create an API client](https://docs.verify.ibm.com/verify/docs/support-developers-create-api-client)

