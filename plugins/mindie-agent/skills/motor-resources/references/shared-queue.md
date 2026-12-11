# Shared environment queue client

Use the existing portal URL and a human-owner-bound Agent credential created in
the portal's account page. Store the token in a private file, never a command
argument, transcript or public config. Set MOTOR_QUEUE_URL (HTTPS),
MOTOR_QUEUE_TOKEN_FILE and MOTOR_QUEUE_CA_FILE (the public portal CA certificate
when self-signed). Do not disable TLS validation or guess an endpoint from cwd.

```bash
python3 <skill>/scripts/resource_queue.py status
python3 <skill>/scripts/resource_queue.py submit --purpose "Motor smoke validation" \
  --minutes 60 --namespace <selected-business-namespace> \
  --session-id <actual-agent-session> --idempotency-key <stable-operation-id>
python3 <skill>/scripts/resource_queue.py claim --request-id <id> --handoff-confirmed
python3 <skill>/scripts/resource_queue.py end --request-id <id> --note "My work stopped; awaiting handoff"
python3 <skill>/scripts/resource_queue.py cancel --request-id <queued-id>
```

These examples are separate actions with distinct scope. --handoff-confirmed
requires actual confirmation, not a flag to add automatically for progress.
No extra owner field is accepted as attribution: the backend derives owner and
contact from the credential. Agent credentials cannot administer member invites
or confirm release. End is not a stop/deletion operation; the user-authorized
workload lifecycle remains with the owning Motor skill.

State is a shared advisory environment booking, with a native Kubernetes Lease
for the current booking holder. Actual Kubernetes NPU requests are observed
separately and never advertised as real-time HBM/device-process ownership. No
expiry, browser disconnect or idle-looking sample automatically releases an active
booking. Release-pending/uncertain tasks block new claims until verified.
