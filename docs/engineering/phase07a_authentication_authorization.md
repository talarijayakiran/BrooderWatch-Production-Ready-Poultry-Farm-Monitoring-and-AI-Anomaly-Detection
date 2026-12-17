# Phase 07A — Authentication and Authorization

## Status and scope

This document records the current MVP implementation in the FastAPI backend
and React frontend. Authentication uses short-lived signed access tokens and a
local JSON user store. It is not a full session or identity-management system.

The backend currently runs as one application process for user-store integrity.
All protected routes require a valid Bearer access token, subject to the role
and farm scopes below. Authentication is not a substitute for TLS or host and
filesystem security.

## Authentication architecture

1. An administrator is created out-of-band with the one-time bootstrap script.
2. The JSON user store contains normalized usernames, Argon2 password hashes,
   roles, farm scopes, account status, timestamps, and a token version.
3. `POST /api/v1/auth/login` verifies the password and issues a signed JWT.
4. Protected requests validate the JWT and load the current user record.
   Current `is_active` and `token_version` values are checked on each request.
5. Backend dependencies enforce authentication, role requirements, and
   farm-scoped access. The frontend keeps the access token only in React
   in-memory state and supplies it to the API client as a Bearer token.

The configured JWT algorithm is HS256. There are no refresh tokens, token
blacklist, persistent browser token storage, external identity provider, or
server-side logout session.

## User JSON schema

The store is `auth/users.json` under `BROODERWATCH_STORAGE_ROOT`. Its
top-level format is:

```json
{
  "schema_version": 1,
  "users": [
    {
      "user_id": "canonical UUID",
      "username": "normalized lowercase username",
      "password_hash": "$argon2id$<encoded Argon2 hash>",
      "role": "farm_viewer",
      "authorized_farm_ids": ["FARM-001"],
      "is_active": true,
      "token_version": 1,
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
    }
  ]
}
```

The hash value and timestamps above illustrate field shape only. Do not copy
them as real credentials or records.

| Field | Constraints and use |
|---|---|
| `schema_version` | Must equal `1`; unsupported or malformed files fail closed. |
| `user_id` | Canonical UUID used as the JWT subject. |
| `username` | Normalized lowercase, 3–128 characters; allowed characters are lowercase ASCII letters, digits, `.`, `_`, `@`, `+`, `-`. |
| `password_hash` | Required encoded Argon2 hash; never returned in public user responses. |
| `role` | `farm_admin`, `farm_operator`, or `farm_viewer`. |
| `authorized_farm_ids` | Non-empty, unique list of valid IDs; wildcard/global IDs are rejected. |
| `is_active` | Inactive users cannot log in; tokens for deactivated accounts are rejected. |
| `token_version` | Integer at least 1, compared with the JWT `tv` claim on each authenticated request. |
| `created_at`, `updated_at` | UTC-aware timestamps. |

Public responses use the `UserPublic` shape and omit `password_hash` and
`token_version`.

## Password hashing

Passwords are hashed and verified with `pwdlib`'s `PasswordHash` configured
with `Argon2Hasher`. Plaintext passwords are not stored or included in
responses or logs. Authentication uses a dummy hash verification for unknown
usernames to reduce timing differences between unknown and known accounts.

Passwords must be 12–128 characters and non-blank; embedded NUL is rejected.
The login response is intentionally uniform for unknown usernames, wrong
passwords, and inactive accounts.

## JWT claims and validation

Issued access tokens contain:

| Claim | Meaning |
|---|---|
| `sub` | Canonical user UUID. |
| `username` | Normalized username at issue time. |
| `role` | Role at issue time. Authorization uses the current stored role. |
| `tv` | Token version at issue time. |
| `iss`, `aud` | Configured issuer and audience. |
| `iat`, `nbf`, `exp` | Issued-at, not-before, and expiration timestamps. |
| `jti` | Unique token identifier; there is no blacklist lookup. |

The verifier restricts algorithms to configured HS256 and requires the claims
above. It checks the signature, issuer, audience, time claims, subject, and
integer token version. It then loads the current user and rejects missing,
inactive, or token-version-mismatched accounts.

Changing a user's role, farm assignments, or active status increments
`token_version`, invalidating their already-issued tokens at the next request.
An update that changes none of those security attributes does not increment
the version.

## Expiration and logout semantics

The access-token lifetime defaults to 30 minutes and is configurable from 1 to
120 minutes. Expiration is enforced by the backend on every authenticated
request. On a protected API `401`, the frontend clears its in-memory auth
state.

For this MVP, **logout clears the client-side in-memory token**. The frontend
attempts `POST /api/v1/auth/logout`, then clears the token and user state even
if that request fails. Reloading or closing the page also drops the in-memory
token.

The logout endpoint authenticates and acknowledges the request but does not
revoke the JWT. **An already-issued JWT remains valid until expiry or
token-version invalidation.** The same token can continue to authenticate
requests until one of those conditions occurs. There is no token blacklist or
server-side session revocation, and the application must not describe logout
as server-side revocation.

## Bootstrap administrator procedure

The bootstrap command creates the first `farm_admin` account and refuses to
bootstrap a second administrator. It prompts twice for the password without
echoing it. Use a unique, high-entropy password and never pass it as a
command-line argument.

### Windows PowerShell, local development

From the repository root, configure the same storage root and signing secret
that the API process will use. For example, generate a signing key in memory
for this PowerShell process; do not print it or paste it into source control:

```powershell
$bytes = New-Object byte[] 48
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$env:BROODERWATCH_JWT_SECRET_KEY = [Convert]::ToBase64String($bytes)
[Array]::Clear($bytes, 0, $bytes.Length)
$rng.Dispose()
$env:BROODERWATCH_STORAGE_ROOT = 'E:\BrooderWatch\data'

& .\.venv\Scripts\python.exe .\backend\scripts\bootstrap_admin.py `
  --username 'owner@example.com' `
  --farm-id 'SYN-FARM-001'
```

Enter and confirm the administrator password at the hidden prompt. Start the
backend from the same PowerShell process if using these temporary environment
variables. A signing key generated this way is lost when the process ends;
for persistent local use, configure the secret through an appropriate
machine-level or development-secret mechanism that is not committed to Git.
Do not use the example farm ID in an environment unless that is the intended
authorization scope.

`--farm-id` can be repeated to grant multiple specific farms. Do not use
wildcard or global identifiers; the implementation rejects them.

### Deployment environment

Bootstrap must execute inside the deployed backend environment, using the
same `BROODERWATCH_STORAGE_ROOT` and the same mounted persistent storage as
the running API. The JWT signing key must be provisioned to the API through
the deployment's protected environment/secret mechanism before serving
login requests. Do not bake the key or administrator password into an image,
container command definition, or repository file.

If a future deployment uses Docker Compose and includes the bootstrap script
in the backend image, run interactively with the actual backend service name:

```powershell
docker compose exec <backend-service> python backend/scripts/bootstrap_admin.py `
  --username 'owner@example.com' `
  --farm-id 'FARM-001'
```

Replace `<backend-service>` with the configured service name. The current
repository does not provide a Compose deployment definition, so no service
name or image path is assumed here. For another deployment system, execute the
same script in the backend container/process with the API's storage mount and
environment. Verify the store is created and protected before enabling
traffic.

## Roles and permissions

| Capability | `farm_admin` | `farm_operator` | `farm_viewer` |
|---|---:|---:|---:|
| Read farms, flocks, observations within assigned farms | Yes | Yes | Yes |
| Read an ingestion result within assigned farms (or own result when no farm identity was accepted) | Yes | Yes | Yes |
| Upload observations for assigned farms | Yes | Yes | No |
| Run an investigation for an assigned farm | Yes | Yes | No |
| Read model status, metadata, and predictions (predictions are farm-filtered) | Yes | Yes | Yes |
| List, create, or update users within the administrator's farm scope | Yes | No | No |
| Access a farm not in the user's assigned farm IDs | No | No | No |

User creation and updates cannot grant farms outside the acting administrator's
own scope. Administrators cannot demote or deactivate their own account.
There is no global/super-admin wildcard scope.

## Complete endpoint access matrix

`Public` means no Bearer token is required. All protected routes require a
valid, active user's access token; the role and farm restrictions are applied
in addition to authentication.

| Method and path | Access | Additional authorization |
|---|---|---|
| `GET /` | Public | None. |
| `GET /api/v1/health` | Public | None. |
| `POST /api/v1/auth/login` | Public | Uniform invalid-credential response; signing key must be configured. |
| `GET /api/v1/auth/me` | Any authenticated role | Returns only the current public user record. |
| `POST /api/v1/auth/logout` | Any authenticated role | Acknowledges only; does not revoke the JWT. |
| `GET /api/v1/users` | `farm_admin` | Returns users whose farm assignments are a subset of the caller's assignments. |
| `POST /api/v1/users` | `farm_admin` | New user's farm IDs must be a subset of caller's farm IDs. |
| `PATCH /api/v1/users/{user_id}` | `farm_admin` | Target must be within caller's farm scope; replacement assignments must remain within scope. |
| `GET /api/v1/farms` | Any authenticated role | Response includes only farms assigned to caller. |
| `GET /api/v1/farms/{farm_id}/flocks` | Any authenticated role | `farm_id` must be assigned to caller. |
| `GET /api/v1/farms/{farm_id}/observations` | Any authenticated role | `farm_id` must be assigned to caller. |
| `POST /api/v1/ingestions` | `farm_admin`, `farm_operator` | Every validated row's farm ID must be assigned before persistence. |
| `GET /api/v1/ingestions/{ingestion_id}` | Any authenticated role | Farm IDs must be within caller scope; a result with no accepted farm identity is visible only to its uploader. Unauthorized farm results are concealed as `404`. |
| `GET /api/v1/model/status` | Any authenticated role | Reports model readiness only. |
| `GET /api/v1/model/metadata` | Any authenticated role | Returns selected model metadata. |
| `GET /api/v1/model/predictions` | Any authenticated role | Predictions are filtered to assigned farm IDs. |
| `POST /api/v1/investigations` | `farm_admin`, `farm_operator` | Request farm ID must be assigned to caller. |

## Farm-scoped authorization

Farm authorization is based on the exact `authorized_farm_ids` stored for the
current user. Farm path parameters are checked against this set; upload rows
and investigation request farm IDs are checked before the operation proceeds.
Farm discovery filters the backend catalog. Prediction responses are filtered
to the same scope. Ingestion result retrieval checks IDs from the validated
record source or, when the result has no farm ID, the uploading user's ID.

Scope violations return `403` for direct farm operations and `404` for
ingestion retrieval to avoid disclosing whether an out-of-scope ingestion
exists. These checks are enforced by the backend, not merely by frontend
visibility or route guards.

## User-store atomicity and concurrency guarantees

The user store is `auth/users.json`, written through a same-directory temporary
file. The write flushes and `fsync`s the file, applies the authentication file
mode on POSIX, then atomically replaces the target with `os.replace`. A failed
write is surfaced as a controlled user-store service failure; it must not be
reported as a successful account change.

`UserStore` serializes operations with an in-process reentrant lock. This
protects simultaneous threads in one process, and atomic replacement prevents
readers from observing a partially written JSON file. It does **not** provide
cross-process locking, multi-worker coordination, distributed transactions,
or safe concurrent writers from independent application processes. Run one
backend process/worker while using this file-backed user store. Back up
`auth/users.json` using an access-controlled procedure.

## POSIX permissions and Windows limitations

On POSIX, startup sets the auth directory to mode `0700`. Authentication
subdirectories are restricted to `0700`; user-store files and atomic temporary
files are restricted to `0600`. Permission-setting errors are no longer
ignored: startup permission errors fail application initialization, and
persistence permission errors fail the user-store write. Atomic replacement
and storage path traversal checks remain in place.

On Windows, `os.chmod` does not provide POSIX-equivalent owner/group/other
access control. The storage implementation intentionally preserves Windows
compatibility and does not claim that its POSIX modes are a Windows ACL
boundary. Administrators must configure and verify NTFS ACLs on the storage
root, especially its `auth` directory, so only the backend service identity
and authorized system administrators can read or modify the user store.
The application does not create or audit NTFS ACLs.

## Configuration and safe setup

`Settings` reads the `BROODERWATCH_` environment prefix and the repository
root `.env` file when present. Do not commit `.env` or paste secret values into
logs, tickets, browser configuration, or this document.

| Variable | Default / validation | Purpose |
|---|---|---|
| `BROODERWATCH_JWT_SECRET_KEY` | Required for login/token verification; at least 32 UTF-8 bytes, nonblank, not a known weak value, and must have sufficient character diversity. | HS256 signing and verification key; configured as `SecretStr`, excluded from settings serialization and repr. |
| `BROODERWATCH_JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30`; range 1–120. | Short-lived access-token lifetime. |
| `BROODERWATCH_JWT_ISSUER` | `brooderwatch`; 1–64 nonblank characters. | Required `iss` claim. |
| `BROODERWATCH_JWT_AUDIENCE` | `brooderwatch-api`; 1–64 nonblank characters. | Required `aud` claim. |
| `BROODERWATCH_JWT_ALGORITHM` | Fixed to `HS256`. | Only accepted signing algorithm. |
| `BROODERWATCH_STORAGE_ROOT` | Project `data/` directory. | Parent of `auth/users.json`, upload and processed storage. |

Set the signing key with an operating-system or deployment secret facility,
not with a frontend `VITE_` variable. The optional CLI `--storage-root`
overrides the configured storage root for bootstrap only; if used, configure
the API with the same root. Do not set `--password-env` in normal operator
procedures; its supported purpose is controlled automation where the secret is
provided by a protected environment mechanism. The interactive hidden prompt
is preferred.

## Frontend in-memory session behavior

`AuthProvider` keeps `accessToken` and `UserPublic` in React state and a token
reference used by the shared API client. It does not write tokens to
`localStorage`, `sessionStorage`, cookies, IndexedDB, or URL state. On logout,
the request helper clears local auth state in `finally`, including when the
API request fails; navigation then returns the user to sign-in. A full page
reload loses the token. Protected frontend routes are for UX only; the
backend remains authoritative.

## Security limitations and deferred improvements

- Logout is client-side only. A copied JWT remains usable until expiration or
  token-version invalidation.
- Password reset, password rotation, account recovery, MFA, and refresh tokens
  are not implemented.
- The JSON user store requires a single backend process and lacks
  cross-process locking.
- Windows NTFS ACLs must be configured outside this application; mode bits
  are not an equivalent ACL guarantee.
- Authenticated API transport must use TLS outside local development.
- Brute-force throttling, lockout policy, and centralized audit retention are
  not implemented.
- Browser in-memory tokens are lost on reload and remain exposed to
  same-origin script execution while the page is active.
- There is no external identity provider or multi-tenant global administrator.

## Verification

After the Phase 07A corrections, the following commands are required. Results
are recorded only after execution:

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests\backend -q` | **195 passed, 1 skipped** in 208.48 seconds using the workspace `.venv` (Python 3.13.4). |
| Focused storage/auth tests: `.\.venv\Scripts\python.exe -m pytest tests\backend\test_storage.py tests\backend\test_auth.py -q` | **26 passed, 1 skipped** in 13.64 seconds. |
| `npm run build` (from `frontend`) | **Passed**; TypeScript check succeeded and Vite built 55 modules. |
| `npm run lint` (from `frontend`) | **Passed** with no diagnostics. |
| `node --test tests/auth.test.ts` (from `frontend`) | **5 passed, 0 failed, 0 skipped**. Includes failed-logout clearing and documentation consistency checks. |
| `git diff --check` | **Passed** (exit code 0). |

The three permission-failure regression tests simulate the POSIX code path and
mock `chmod` failures so they execute on the Windows development host. They
verify that failures are surfaced, a failed plain write leaves no user file,
and a failed atomic user-store write leaves no published target or temporary
file. They do not test Windows NTFS ACL enforcement; the application does not
manage those ACLs.
