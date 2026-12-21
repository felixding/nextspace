# Default Save fitting benchmark

The [Save recipe](../../save.json) uses the same recorded Intel Tiger native sheet as regular Cancel. Its exact evaluation crop is the regular blue default Save at the registered pulse phase 0.9574468085106383. The 91×34 logical cell and three-point margin produce a 97×40 reference.

The RGB fit reuses the analytic cap/fill and native-density C rasterization. The fitted Go-derived caption seed contains independent vector control points and topology. The original screenshot, face replay and coverage data remain in the private reference fixture. The generated C renderer takes a caller-provided backdrop and contains no original image or font resources.

Prepare and fit from the project root with the dependencies described in `docs/newstep.md`.

```sh
python3 -B Tests/Tiger/fit-control.py prepare \
  --case Tests/Tiger/Fitting/save.json \
  --output .build/tiger/fitting/save-reference.npz
python3 -B Tests/Tiger/fit-control.py fit \
  --case Tests/Tiger/Fitting/save.json \
  --reference .build/tiger/fitting/save-reference.npz \
  --output .build/tiger/fitting/save-verified
```

Use `--cold-caption` to start from the licensed independent Go font, or `--renderer-root` to benchmark the pinned sources from an isolated checkout. The default uses the pinned analytical contour seed, then runs the interval and native C refinements, compiles the geometry and measures the full RGB raster at all five densities. The receipt, native crops, reconstruction and pixel-difference PNGs are retained even when a comparison fails.

The benchmark reproduced the Cancel pilot in 114.40 seconds after 9.53 seconds of reference preparation. The first-time Save development fit required additional contour and color-model experiments. Subsequent seeded Save regeneration took 19.14, 24.08 and 20.32 seconds, following an 8.91-second reference preparation. The runs generated identical parameter headers and native images at all five densities. The unoccluded face comparison had zero differing pixels in every RGB channel. Seven of the 3,880 full 1× pixels differed in the caption (99.82% pixel equality, maximum channel error 39). Those discrepancies remain in the higher-density logical reconstructions and the recipe reports failure. The 200% area-average comparison preserves the generated 1× anchor and fractional comparison uses the native renderer and the logical reconstruction. The fixed pulse-phase experiment has its own offline evidence and does not qualify the complete animated default-button role in installed controls.
