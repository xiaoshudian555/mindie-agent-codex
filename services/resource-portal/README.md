# Shared smoke-environment resource portal

A small, dependency-free Python 3.10+ HTTPS application. People and Agents use
one owner-bound FIFO for an existing Kubernetes smoke environment. It records
coordinated environment use; it does not schedule physical NPUs, stop workloads,
or enforce isolation against direct SSH/kubectl users.

## Included

- Invitation-only registration. An administrator supplies the responsible
  person's name and reachable contact before creating a one-use invite.
- Password hashing, Secure/HttpOnly browser sessions, same-origin write checks,
  expiring/revocable owner-bound Agent tokens, role checks and operation audit.
- One whole-environment FIFO: queued → claiming → active → release_pending →
  releasing → finished, with cancellation and uncertain-state reconciliation.
- Kubernetes nodes and active NPU-requesting Pods observed read-only. These are
  declared resource requests, not hardware process/HBM availability measurements.
- Native Kubernetes Lease holder with resourceVersion conflict checking. A
  booking is not a Kubernetes scheduler reservation and cannot stop unrelated
  users or Pods from using devices.
- No automatic release on browser closure, heartbeat loss or estimated end.
  The holder requests handoff; a web administrator confirms after checking it.
- The Agent client is part of motor-resources at
  `plugins/mindie-agent/skills/motor-resources/scripts/resource_queue.py`.

## Files and deployment

`server.py` owns the HTTP boundary; `store.py` owns account/attribution/booking
transactions; `cluster.py` owns read-only observations and the portal Lease;
`static/` provides the buildless UI. `install_host.py` installs only this
application's host files, user, systemd unit, namespace, RBAC and Lease.

The selected host must already have Python 3.10+, kubectl, systemd, openssl and
an explicitly selected administrator Kubernetes context. No pip install, image
pull, driver update or existing workload mutation is performed.

Copy this directory to a NEW task-owned `/opt/mindie-resource-portal` directory.
Before installation create `deployment-marker.json` with a stable random
installation ID. Retain it for future updates; the installer refuses resources
with different ownership markers.

```json
{"component":"mindie-resource-portal","installation":"<stable-random-id>"}
```

```bash
sudo python3 /opt/mindie-resource-portal/install_host.py \
  --host <master-IP> --port 18443 --context <selected-admin-context> \
  --admin <owner-account> --contact '<reachable-IM-or-email>'
```

Initial login information is generated ON the server at
`/root/.mindie-resource-portal-initial-login.json`, mode 0600. The installer never
prints its password. The administrator retrieves it through an authorized
server-local channel and changes the password in the account page. Password
changes revoke all existing sessions and Agent tokens. Do not commit or export
that file as a source artifact.

Persistent files: `/var/lib/mindie-resource-portal/portal.sqlite3` (keep and back
up), `/etc/mindie-resource-portal/` (configuration, least-privilege kubeconfig,
TLS material), and `mindie-resource-portal.service` (enabled at boot).
The service runs as the dedicated `mindie-portal` system account. It uses a
self-signed certificate by default; distribute the PUBLIC certificate for
client trust, never its private key. This is not a publicly trusted certificate.

The scoped ServiceAccount can list/get nodes and Pods, and get/update/patch
ONLY the named Lease in the application namespace. It cannot create/delete
Pods or edit nodes. A 720h token is requested; actual expiry is recorded in the
config. Renew before the recorded expiry by rerunning the same owned installer;
it preserves accounts, booking history and the existing Lease. Keep the same
installation marker. Certificate renewal and external SSO are not automated.

## User and Agent workflow

1. Administrator logs in and creates an invite with confirmed owner/contact.
2. Recipient registers with that invite; the server takes profile information
   from the invite, ignoring client-supplied alternate attribution.
3. User submits a purpose, expected minutes and optional business namespace.
4. Queue head claims after explicit handoff confirmation. This does not stop
   anything or imply workload authorization.
5. Owner finishes their authorized work and requests handoff. Administrator
   confirms; only then is the booking Lease released for the next request.

In the account page, create an Agent token and save it in a private file. The
Agent's owner/contact comes from that credential, with a label and session ID
identifying the executor. Agent tokens cannot invoke admin powers even when
issued by an administrator. Browser and Agent requests use the same backend.

```bash
export MOTOR_QUEUE_URL=https://<master-IP>:18443
export MOTOR_QUEUE_CA_FILE=<public-portal-certificate>
export MOTOR_QUEUE_TOKEN_FILE=<private-agent-token-file>
python3 <motor-resources-skill>/scripts/resource_queue.py status
python3 <motor-resources-skill>/scripts/resource_queue.py submit \
  --purpose 'Motor smoke check' --minutes 60 --session-id <actual-session> \
  --idempotency-key <stable-operation-id>
```

CLI also supports claim, end and cancel. It validates TLS, connects directly
without an ambient HTTP proxy and never sends credentials as shell arguments.
No automatic retry of writes: inspect state using the same request/idempotency
identity after an uncertain reply. Tokens expire after 30 days or can be revoked
in the page. Initial password and tokens are separate credentials.

## First-version boundaries

This is an environment booking system, not a multi-tenant Kubernetes scheduler.
The backend uses one persistent FIFO and one native Lease rather than applying
coordinator's bare-metal NPU queue to scheduler-owned cards. The shared Agent
plugin/remote-dev is reused for workflow and deployment; no coordinator runtime
fork or second physical allocator is introduced. npu-top HBM/process monitoring
and coordinator bare-metal leases are not integrated in this cluster prototype.

Contacts are confirmed by invitation administrators, not enterprise-directory
or IM verification. There is no SSO, scheduled booking/backfill, auto-provisioning,
auto-kill, workload teardown, unattended release, or owner self-service contact
change. All users must follow the shared booking process for it to coordinate
use. Unregistered activity remains possible and is shown as cluster load, not
attributed to a guessed person.

One portal instance is supported. Do not run independent database copies as
separate allocation authorities. Back up the database and configuration securely.
If reply/Lease state is uncertain, block new claims and use administrator
reconciliation; never clear a holder simply because it looks idle.

## Validation

Tests live in `tests/test_resource_portal.py`: identity binding, invitation
single use, privilege separation, idempotency, FIFO, concurrent claims, uncertain
write handling, admin-confirmed release, restart persistence, revocation, real
HTTP response shape and same-origin enforcement.

This revision's actual deployment also passed real HTTPS API registration/login,
owner binding, actual bundled Agent CLI submission/cancellation, shared FIFO,
Kubernetes Lease acquisition/release, service restart and restricted RBAC checks.
Temporary validation credentials were used only on the server and revoked;
initial password was not read or exported. Test requests were finished/cancelled,
with audit/history retained. No business workload was created or deleted.

Desktop/mobile login rendering, anonymous dashboard hiding, and failed-login UI
were checked in a real browser. Authenticated dashboard browser interaction was
not tested: initial password export was denied by automatic review, and the
server had no installed browser. No browser was installed on the master. Real
server-side authenticated API/CLI acceptance is separate from that browser limit.
