# Shared smoke-environment resource portal

A small, dependency-free Python 3.10+ HTTPS application. People and Agents use
one owner-bound FIFO for an existing Kubernetes smoke environment. It records
coordinated environment use; it does not schedule physical NPUs, stop workloads,
or enforce isolation against direct SSH/kubectl users.

## Included

- Permanent/temporary owner whitelist with immediate revocation. New members
  use an account-bound one-use invitation. Existing accounts migrate once.
- Browser-confirmed Agent enrollment: bundled public trust, private credential
  storage, rotating automatic renewal, no manual token or certificate setup.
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

The recommended Agent workflow needs no environment variables. The fork bundles
its selected smoke portal origin and PUBLIC certificate in
`motor-resources/scripts/portal-default.json`. The client validates TLS; this
trust applies only to the bundled origin and does not modify system trust.

```bash
python3 <motor-resources-skill>/scripts/resource_queue.py status \
  --session-id <actual-session>
```

On first use, exit 4 returns only a browser link/code and expiry. The owner logs
into their own browser account, checks the code/Agent and confirms. Run again
(or `connect --wait 45`) to complete private local enrollment. Tokens and renewal
secrets never appear in stdout. The owner must be on an active whitelist.
New members still register using an administrator-issued, account-bound invite;
a whitelisted name alone cannot establish identity.

One-hour access credentials renew automatically with rotating, one-use renewal
secrets. Renewal lasts at most 30 days since last renewal and is capped by any
temporary whitelist deadline. The client normalizes expiry against the trusted
HTTPS server Date, avoiding premature renewals from local clock skew. Credentials
live in a private per-origin user data directory, with POSIX directory/file modes
0700/0600. The account page lists and revokes automatic connections; whitelist
changes revoke all of that owner's existing grants. Re-enabling cannot revive
old secrets. Password changes revoke all sessions and connections.

```bash
python3 <motor-resources-skill>/scripts/resource_queue.py submit \
  --purpose 'Motor smoke check' --minutes 60 --session-id <actual-session> \
  --idempotency-key <stable-operation-id>
```

CLI also supports claim, end and cancel. These remain separate authorized
actions; enrollment is not an instruction to submit or claim. No automatic retry
of queue writes: reconcile the original operation before resubmitting. A lost
renewal reply can require a fresh browser confirmation. Expired or revoked
owners do not automatically release bookings or stop workloads.

Legacy `MOTOR_QUEUE_URL`, `MOTOR_QUEUE_CA_FILE`, `MOTOR_QUEUE_TOKEN_FILE` overrides
remain supported. Other origins require system-trusted HTTPS or an explicit CA.
A changed bundled certificate fails closed; update trusted public material through
the plugin distribution, never trust a network-downloaded replacement blindly.

Chinese usage and whitelist administration: [one-confirmation onboarding](../../docs/resource-portal-onboarding.md).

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

Tests live in `tests/test_resource_portal.py` and `tests/test_portal_onboarding.py`: identity binding, invitation
single use, privilege separation, idempotency, FIFO, concurrent claims, uncertain
write handling, admin-confirmed release, restart persistence, revocation, real
HTTP response shape and same-origin enforcement.

This revision's actual deployment also passed real HTTPS API registration/login,
owner binding, actual bundled Agent CLI submission/cancellation, shared FIFO,
Kubernetes Lease acquisition/release, service restart and restricted RBAC checks.
The initial password was not read or exported. The first deployment used
server-local temporary credentials; onboarding acceptance uses a separate
task-created test owner and isolated browser/client, then revokes all test access. Test requests were finished/cancelled,
with audit/history retained. No business workload was created or deleted.

Browser acceptance covers desktop/mobile login and the authenticated account
page, actual confirmation button, connection listing and revocation. Real CLI
acceptance covers no manual token/CA setup, the same FIFO, automatic renewal,
permanent whitelist, temporary expiry and disablement. No business workloads are
created or deleted. Detailed target evidence and uncovered areas are recorded
in the deployment maintenance note rather than inferred from unit tests.
