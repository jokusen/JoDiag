# Managed JoTasks rollout: JoDiag development cycle

Status: source-only; **NO_GO for scheduled production** until the managed
owner registers a dedicated scope and independently approves the host and
schedule. The earlier jotasks-development.patch targets a historical
checkout, not the current managed owner. Do not apply it to the live owner.

## Read-only rollout check

Use python3 -m jodiag.development_release on musik1. This reads the
currently installed managed owner's own resource observations and host
receipt reader. An available receipt is not a grant. No receipt is
created by JoDiag. A missing profile, missing independent receipt, or
unverified scope is a hard blocker. No alternative timer is installed.

## Source and execution contract

Proposed distinct routine: jodiag-offline-development-v1. Register it
alongside, never in place of, the existing JoTasks regression profile.
Bind the exact reviewed JoDiag Git revision, source inventory, workload,
fixture bounds, database schema, custody, CPU/memory/task/time limits and
daily schedule to the managed owner's existing scoped approval machinery.
Do not accept a path, shell command, seed range, digest or test override
from mobile/GitHub queue requests.

- Read-only reviewed source snapshot, no network, no device access.
- Proposed limits: 20% CPU, 1 GiB RAM, 64 tasks, 60 seconds for the
  bounded exploration workload; separate full-suite profile if needed.
- Recheck the existing host/resource and JoData deferral gates before
  admission and execution; do not lower the 32 GiB reserve.
- Snapshot the private evidence database transactionally. The sandbox
  uses only its private scratch copy; a reviewed owner-side import must
  verify the receipt, source binding, results and exact selected seeds
  before persisting outcomes in the authoritative database. The persistent
  database is not directly writable by the sandbox.
- Preserve old failures. A later pass is additional evidence, not closure.
  The development_store transaction serializes concurrent selections.
- No backfill, automatic retry, software installation, hardware action
  or automatic merge. Daily scheduling uses the existing owner path only.
- New correction candidates must pass isolated unit and scenario
  comparisons; promotion is a separate approved release operation.

## Required rollout gates

1. Dedicated profile implementation and tests in the managed JoTasks
   successor source (existing schedule/authority/custody gates unchanged).
2. Exact-head regression, native sandbox containment/cleanup, resource
   qualification and independently issued host evidence.
3. Verified database backup and migration/import, reviewed release and
   rollback package, local operator/root authorization under the existing
   managed upgrade contract. No unapproved release installation.
4. Fresh scoped approval and daily schedule, first real job receipt,
   database integrity and no duplicate selection verified.
5. On denial, record the reason and leave all existing services unchanged.

JoDiag's local manual development tests remain independent of this
production admission decision.

## 2026-12-20 follow-up

The generic systemd user-unit trial failed before Python at CAPABILITIES
(the journal reports failure to drop capabilities). The installed
root-pinned native launcher passed its read-only custody check and the
existing managed owner's inert held-probe diagnostic on the exact
reviewed JoTasks pilot snapshot. Its independent observer verified
separate namespaces, mount allowlist, private devices, no effective
privileges, read-only source, resource bounds and cleanup. This is
not the real JoDiag workload, a prelaunch certificate or a grant.

The current installed kernel monitor passed the pinned finite-window
reader with zero relevant classified errors. The passive host review
still requires independent rescue clearance for the legacy scope.
The distinct scoped issuer/collector and a dedicated JoDiag scope
remain unqualified for unattended production. No live configuration,
receipt, approval, service or schedule was changed.

The new jodiag.development_handoff module implements a local fixture
of the owner/worker data contract. The owner selects seeds and retains
the exact request, source fingerprint and prior database report state;
the worker returns only synthetic rows, without a database path or
commands. The owner-side fixture importer rejects changed scope,
missing/reordered cases, unknown checks, stale selections and replay.
It uses one SQLite transaction. Matching fields are not proof that
the worker executed correctly. Production must integrate independently
verified containment, cleanup, durable job identity and custody before
import. Other projects need separately reviewed fixed adapters; do
not treat this as an arbitrary command interface.
