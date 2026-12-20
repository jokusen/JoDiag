# JoTasks integration candidate

Patch for JoTasks source revision 2c42f83, tested using an isolated archive
of that revision and temporary queue/config database. Adds a fixed local
one-shot job only. No shell inputs, GitHub jobs or repetition permitted.
Writes the separate evidence database under JoTasks DATA (the directory
already writable by its service), not the JoDiag private directory.
The production worker, service, queue and data have not been changed.
Before activation: review the current source revision and allowlist,
choose an explicit migration of the existing JoDiag evidence database,
test service sandbox/CPU quota, and approve a service rollout. Do not
apply to an unrelated revision automatically.
