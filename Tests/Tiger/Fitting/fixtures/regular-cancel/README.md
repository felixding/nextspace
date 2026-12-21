# Independent rounded Cancel fitting inputs

This is a development fixture for the original Tiger regular idle Cancel comparison. The control raster is generated from independently drawn geometric shapes and the independently licensed Go Regular glyph outlines. The private reference screenshot and original replay inputs remain under `.build/tiger/`.

The recipe in [cancel.json](../../cancel.json) pins every computational input by SHA-256. The files here preserve the warm-start inputs from the successful pilot, before the final round of fitting.

- `v3-result.json` supplies analytic face geometry, lighting and ramp seeds. `v13-seed.json` supplies coefficients for the continuous correction basis prior to the last rounding fit.
- `outline-caption-final-result.json` supplies the subdivided independent Go glyph curves before their last interval optimization.
- The `hidpi/refinement/` inputs supply the continuous geometry and vector caption seeds before the final high-density fit. The optical hint seed is used to check that the phase search reproduces its starting candidates.
- The older visual C renderer and `visual_parameters.h` provide the independently drawn contrast baseline at 2×. The target for direct 1× qualification is still the pinned actual Tiger screenshot.
- The C files are development renderer templates. Generated parameter headers and candidate binaries are produced in the requested project-local output directory.

The fixture contains numerical shape and lighting parameters, C source and Go-derived contour coefficients. It contains no reference screenshots, raster artwork, original glyph masks, extracted resources, or original executable code.
