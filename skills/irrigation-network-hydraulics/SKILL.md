---
name: irrigation-network-hydraulics
description: Compare steady-state outlet flow and residual pressure head in a modelled irrigation network. Use for EPANET LPS cases including a branch opening or closing.
---

# Compare irrigation outlets

Collect the supply water level, elevation at each junction, pipe lengths, internal diameters, roughness model, demand and valve state. Use a self-contained EPANET input with flow units LPS and duration zero. State which quantities came from measurement and which were assumed. Only run trusted local network models.

From the toolbox root on Windows x86-64 with 64-bit Python, install the pinned engine once and run each case. [OpenWaterAnalytics EPANET 2.3.5](https://github.com/OpenWaterAnalytics/EPANET/releases/tag/v2.3.5)

```shell
python tools/prepare_runtime.py epanet
python skills/irrigation-network-hydraulics/scripts/hydraulics.py examples/irrigation/both-open.inp
python skills/irrigation-network-hydraulics/scripts/hydraulics.py examples/irrigation/near-closed.inp
```

Read `pressureHead_m` and `connectedToSource` for the requested outlets. Report the continuity residual in L/s. A disconnected node has no reported pressure head. The example sets a closed branch's withdrawal to zero. Its constant-demand model does not predict a real emitter's pressure-dependent delivery. Use measured supply, emitter curves and operating conditions for a site-specific answer.
