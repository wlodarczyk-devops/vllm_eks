# AI workload platform

The platform accepts workload intent and checks it against trusted policy.

## Language

**Workload**:
A managed training run or inference deployment with an identity and lifecycle state.
_Avoid_: Request, prediction

**Workload spec**:
The requested configuration of a **Workload**, distinct from its observed lifecycle state.
_Avoid_: Status

**Dataset reference**:
A versioned dataset location together with its manifest location and data format.
_Avoid_: Dataset contents

**Workload policy**:
Platform-owned limits and allowed models, namespaces, and dataset locations for a **Workload**.
_Avoid_: Client preferences
