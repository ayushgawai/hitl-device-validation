"""HITL hardware-in-the-loop validation rig (simulated).

Modules:
- device_sim: device simulator (SO-101-style 6-DOF arm, serial telemetry)
- flash: firmware flash + boot verification
- telemetry: timestamped telemetry stream with loss injection
- gates: HITL pass/fail gates
- cli: `hitl validate` / `hitl benchmark` command line interface
"""

__version__ = "0.1.0"
