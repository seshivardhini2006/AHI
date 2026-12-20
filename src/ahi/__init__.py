"""AHI (Adaptive Hydraulic Intelligence) hydraulic foundation.

The package is split into six layers:

* :mod:`ahi.domain` - solver-independent hydraulic network definitions.
* :mod:`ahi.engineering` - independent SI engineering calculations.
* :mod:`ahi.simulation` - the EPANET/WNTR adapter and AHI-owned result types.
* :mod:`ahi.synthetic` - reproducible synthetic scenario and observation
  generation (WP03) built on the layers above.
* :mod:`ahi.calibration` - parameter identifiability and bounded robust
  calibration (WP04) over the frozen layers above.
* :mod:`ahi.reconciliation` - sparse-observation reconciliation (WP05) that
  preserves unknowns and abstains when observability fails.

No WNTR or EPANET object is permitted to cross into the domain layer.
"""

from __future__ import annotations

__version__ = "0.2.0"
