## ADR-006: Forward Curve Interpolation - Cubic Spline with Arbitrage-Free Constraints

**Context:** Forward curve construction takes discrete settlement prices for specific contract months and interpolates a continuous curve. The interpolation method affects both the visual smoothness of the curve and the financial validity of interpolated prices.

**Options Considered:**
- Linear interpolation (simple, no overshooting, but creates angular curves)
- Cubic spline - natural boundary conditions (smooth, standard in quant finance)
- Cubic spline - not-a-knot boundary conditions (alternative smoothness)
- Monotone piecewise cubic Hermite (PCHIP - preserves monotonicity)
- Nelson-Siegel / Svensson parametric models (standard for yield curves)

**Decision:** Cubic spline with natural boundary conditions, post-hoc arbitrage-free adjustment

**Rationale:** Cubic spline interpolation is the industry standard for forward curves in commodities. scipy.interpolate.CubicSpline with bc_type='natural' produces C2-continuous curves (continuous second derivative) which look professional and avoid the angular artifacts of linear interpolation.

The arbitrage-free constraint is applied as a post-processing step rather than built into the interpolation. For storable commodities, the no-arbitrage condition is: F(t) <= S * e^((r+u-y)*t) where r = risk-free rate, u = storage cost and y = convenience yield. We enforce this by clamping interpolated values that violate the bound. This is simpler and more transparent than constrained optimization approaches.

Linear interpolation is too crude for a portfolio piece. PCHIP preserves monotonicity (useful when the curve shouldn't oscillate between knots) and should be available as an alternative. Nelson-Siegel is designed for yield curves (interest rates) and doesn't map well to commodity term structures without modification.

**Consequences:**
- scipy.interpolate.CubicSpline as the primary interpolation engine
- PCHIP available as alternative via configuration
- Arbitrage-free enforcement as a separate validation step (not baked into interpolation)
- Curve metadata includes: interpolation method, constraint violations detected, data points used
- Jupyter notebook demonstrates visual comparison of interpolation methods
- Tests validate arbitrage-free property on constructed curves
- Implemented as a dbt Python model that reads from market.settlements and writes to analytics.forward_curves

**Revisit Trigger:** If the curve exhibits unrealistic oscillation between knot points (common with sparse data), switch to PCHIP as default. If Vadar Alpha's team uses a different approach (likely, given Pounds' quant background), adapt to match.

---
