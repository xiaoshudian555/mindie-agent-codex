# Motor diagnosis decision boundaries

| Observed evidence | Investigate |
| --- | --- |
| API/RBAC, scheduler/operator, NPU capacity, image access, storage, mount or network failure | environment |
| Argument parsing, deployer traceback, template translation or apply orchestration | deployer |
| Invalid native config, differing model/parallel settings, or config/YAML/ConfigMap/Pod drift | configuration |
| Component/engine starts then crashes, hangs or fails registration | runtime-code |
| Controller/Coordinator topology does not converge | control-plane registration and observed topology |
| Readiness passes but inference fails | inference Service, endpoint, protocol, routing and engine evidence |
| Port-forward cannot start | client access path first, not automatically a Motor defect |

The failed stage is a hint. A bad image value is configuration; a valid image
with registry denial is environment; a correct image lost during YAML generation
is deployer. Expand domains only as evidence crosses boundaries.

For scheduling/image failures, correlate Pod reason/events and node conditions.
For runtime failures, correlate current/previous container logs, actual package
paths and relevant Motor/vLLM/Ascend revision. For registration failure, compare
expected P/D topology with control-plane logs and current endpoint visibility.
For precision-recovery termination, distinguish an intentional Controller action
from the underlying precision alarm; a kill log alone does not prove bad output.
Read current target source/callers when available; if unavailable report the
limit rather than invent a code root cause. Performance attribution, accuracy
evaluation and fault injection remain outside this initial basic integration.

Stop when a causal evidence chain supports a root cause or the remaining
hypotheses cannot be discriminated with available read-only facts. Return the
missing evidence and next check in the latter case.
