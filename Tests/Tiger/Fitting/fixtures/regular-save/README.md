# Default Save fitting benchmark

The [Save recipe](../../save.json) uses the same recorded Intel Tiger native sheet as regular Cancel. Its exact evaluation crop is the regular blue default Save at the registered pulse phase 0.9574468085106383. The 91×34 logical cell and three-point margin produce a 97×40 reference.

The canonical Save and Cancel recipes use the same AppKit pipeline, original-reference adapter, rounded geometry model and signed-area vector solver. The fitted Go-derived caption seed contains independent vector control points and topology. The original screenshot, face replay and coverage data remain in the private reference fixture. The generated C renderer takes a caller-provided backdrop and contains no original image or font resources.

Prepare and fit from the project root with the dependencies described in `docs/newstep.md`.

```sh
python3 -B Tests/Tiger/fit-control.py prepare \
  --case Tests/Tiger/Fitting/save.json \
  --output .build/tiger/fitting/save-reference.npz
python3 -B Tests/Tiger/fit-control.py fit \
  --case Tests/Tiger/Fitting/save.json \
  --reference .build/tiger/fitting/save-reference.npz \
  --output .build/tiger/fitting/save-verified --verify-accepted
```

Use `--cold-caption` to start from the licensed independent Go font, or `--renderer-root` to benchmark the pinned sources from an isolated checkout. The default uses the pinned analytical contour seed, validates the geometry and individual glyphs, and refits any residual using signed-area optimization. The original per-glyph coverage is private evaluation data. Fit the signed area before the rasterizer's coverage clamp, which otherwise has a zero gradient on saturated pixels. Remove fitted contour loops at their vector intersections and refit the remaining area, then compile the native C renderer and measure the full RGB raster at all five densities. `--verify-accepted` checks the exact accepted native raster hashes. The receipt, native crops, reconstruction and pixel-difference PNGs are retained even when a comparison fails.

The corrected workflow eliminated the earlier seven differing Save caption pixels. A cold regeneration from the licensed font completed in 113.25 seconds, including the automatic contour subdivision retry. Recording the selected initial subdivision settings reduced the next independent cold regeneration to 59.69 seconds. The seeded regeneration completed in 7.39 seconds, following a 9.03-second reference preparation. Every glyph has zero contour crossings and exact measured coverage. The full RGB screenshot and all logical reconstructions have zero differing pixels and zero maximum channel error, including exact ordinary area averaging at 200%. The seeded and repeated cold regenerations produced identical parameter headers and matched the accepted native raster hashes at every density. The regular Cancel recipe also passed its original comparisons and accepted native raster hashes after the workflow change. The fixed pulse-phase experiment has offline evidence. Complete installed qualification of the animated default-button role requires its own state and behavior matrix.
