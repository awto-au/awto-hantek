"""
hantek1008 — unified driver package for the Hantek 1008C USB oscilloscope.

Driver is derived from:
  - mfg92/hantek1008py (original reverse-engineered protocol, Apache 2.0)
  - LyndonTate/hantek1008c-linux-gui vendor/hantek1008.py (most complete)

Improvements over upstream:
  - overrides fallback handles both @overrides and @overrides(...) (Python 3.14+)
  - All unit-specific assert checks replaced with log.debug()
  - Thread-safe trigger level / pre-trigger queuing
  - reconfigure() — change channels/settings without full USB reinit
  - set_free_run() — untriggered continuous capture
  - Dynamic _hw_trigger_ac_payload() scales pre-trigger depth by channel count
  - Per-cycle warm-up commands for fast timebase (ns_per_div <= 100us)
"""
from .driver import (
    CorrectionDataType,
    Hantek1008,
    Hantek1008Raw,
    ZeroOffsetShiftCompensationFunctionType,
)

__all__ = [
    "CorrectionDataType",
    "Hantek1008",
    "Hantek1008Raw",
    "ZeroOffsetShiftCompensationFunctionType",
]
