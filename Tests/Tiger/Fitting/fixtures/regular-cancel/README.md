# Independent rounded Cancel fitting inputs

This is a development fixture for the original Tiger regular idle Cancel comparison. The control raster is generated from independently drawn geometric shapes and the independently licensed Go Regular glyph outlines. The private reference screenshot and original replay inputs remain under `.build/tiger/`.

The canonical [Cancel recipe](../../cancel.json) uses the same shared AppKit pipeline, rounded-button model and reference adapter as Save. `rounded-caption-seed.json` contains the independent vector contours adapted by the shared signed-area solver from the previous independent Go outlines. The recipe pins the original reference, model sources, seed and accepted common-model native bytes; use the same `prepare`, `fit`, `qualify` and `finalize-review` commands for every AppKit control recipe. The seeded common-model fit passes exactly. The experimental font-only cold start for Cancel retained unresolved uppercase-C coverage errors and was stopped; new controls must supply an independent starting seed appropriate to their measured geometry or pass the cold optimization before claiming qualification.

The [installed recipe](installed-recipe.json) preserves the historical renderer and evidence of the previously delivered regular Cancel implementation. Its older independent source inputs are retained for reproducing that specific qualified build, including its service and state qualification.

- `v3-result.json` supplies analytic face geometry, lighting and ramp seeds. `v13-seed.json` supplies coefficients for the continuous correction basis prior to the last rounding fit.
- `outline-caption-final-result.json` supplies the subdivided independent Go glyph curves before their last interval optimization.
- The `hidpi/refinement/` inputs supply the continuous geometry and vector caption seeds before the final high-density fit. The optical hint seed is used to check that the phase search reproduces its starting candidates.
- The older visual C renderer and `visual_parameters.h` provide the independently drawn contrast baseline at 2×. The target for direct 1× qualification is still the pinned actual Tiger screenshot.
- The C files are development renderer templates. Generated parameter headers and candidate binaries are produced in the requested project-local output directory.
- `qualified/` contains the historical independently fitted cap and fill coefficients, vector contours, optical phases and reviewed high-density geometry for auditing the installed renderer. The common model uses the canonical recipe and the shared model's independent parameters instead.

The fixture contains numerical shape and lighting parameters, C source and Go-derived contour coefficients. It contains no reference screenshots, raster artwork, original glyph masks, extracted resources, or original executable code.
