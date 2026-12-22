# Migrating AquaOS into NEXTSPACE

**Reproduce the complete Mac OS X Tiger Aqua experience in NEXTSPACE, aiming for 100% pixel and behavior fidelity.** Redraw the entire interface ourselves. Never commit Apple assets to this repository.

When asked to implement this plan, focus solely on migrating AquaOS into the current NEXTSPACE checkout. Start with Milestone 1 and follow the AquaOS workflow one control at a time, beginning with the ordinary push button. The migration includes the Appearance settings needed to preview and reverse each change.

Keep one Objective-C/GNUstep desktop, one Dock and one System Preferences app. NeXTSTEP and Tiger are themes of the same desktop. Each theme determines its appearance and behavior, including controls, menus, the Dock and window presentation. Other conversations can develop NEXTSPACE independently in this checkout. Leave general Preferences development and unrelated features to their own requests. The migration requires no second conversation or worktree.

## Milestone 1 — Tiger push buttons in the existing desktop

**Planned.** In **System Preferences → Appearance**, select **Tiger** under **Theme**. The push buttons in existing windows should immediately look and behave like Tiger. **Select NeXTSTEP and those same buttons must immediately regain their original NeXTSTEP appearance and behavior.** No app relaunch, logout, rebuild or second preview.

| Selection | What the user sees |
| --- | --- |
| NeXTSTEP on initial launch | The current desktop and its original NeXTSTEP push buttons. |
| Tiger | Tiger push buttons in already-open and newly opened windows. The rest of the interface retains its existing appearance, including the Dock, menus, window frames and other control types. |
| NeXTSTEP again | The original NeXTSTEP buttons in those same windows and in every subsequently opened window. No residual Tiger sizing, shadows, focus rings, animation or input behavior. |

### Implementation order

1. [Recover the reusable AquaOS work](#recover-the-aquaos-baseline) and run the original Tiger button replays before changing production behavior.
2. Follow the [control ownership and behavior workflow](#control-ownership-and-behavior-workflow) and the [procedural drawing and verification workflow](#procedural-drawing-and-verification-workflow), then [bring up the native button](#bring-up-the-native-tiger-push-button) in shared AppKit, keeping NeXTSTEP as the default.
3. [Wire Appearance to Workspace](#appearance-toggle) and [test the live switch](#test-the-switch-in-existing-windows) in running applications.
4. [Verify the toolkit paths](#restore-cumulative-toolkit-coverage) for push buttons and meet the [Milestone 1 acceptance checks](#milestone-1-acceptance-checks) on [one packaged build](#one-preview-and-one-release). Report what passed and what remains open before moving to later Aqua work.

## Tiger fidelity and original artwork

The target is the experience of using Tiger from login through logout. It covers the desktop, shell, window management, applications, shared AppKit behavior and Linux toolkit integration. Compare whole workflows as well as individual components. The order in which we build them does not limit the scope.

- **Appearance.** Recreate the geometry, typography, materials, lighting, compositing, focus, animation and transitions with our own drawing code and artwork. Check complete windows and the surrounding desktop in context. Keep the same design across display densities.
- **Behavior.** Reproduce how actions begin, change and end across applications and the shell. Check focus and activation, keyboard and pointer input, command routing, accessibility, drag and drop, cancellation, timing, state restoration and the effects on other windows.
- **Evidence.** Compare deterministic 1× frames against Intel Tiger at matching sizes, state, time and background. The target is zero differing pixels. Compare event order, timing, state and visible results independently. Record capture uncertainty, substitutions and missing comparisons as open. An isolated match cannot establish desktop fidelity.

### Keep Apple assets out of Git

Use Tiger as a private reference for measurement and verification. Build, install and run Aqua from project sources and redistributable dependencies alone. No Apple installation media or extracted resource pack should be required to use Aqua.

| Location | What belongs there |
| --- | --- |
| NEXTSPACE repository | Our drawing and interaction code, original artwork, reviewed test and analysis tools, measurement specifications, behavioral assertions, hashes and provenance notes. Document artwork sources in [Artwork Sources](Artwork-Sources.md). |
| Ignored `.build/tiger/` | Local reference media, extracted resources, original binaries, translated reference outputs, screenshots, pixel comparisons, traces containing original data and private archives. Keep these outside source snapshots, packages and uploaded test artifacts. |
| Preview and release packages | The same independently drawn interface used in the fidelity tests. Use original or suitably licensed substitutes for fonts and other resources. Record visible differences instead of using Apple data to close a gap. |

1. Import reviewed files individually. AquaOS already tracks Tiger resources in `src/tiger/` and reference captures in `tests/`. Leave its Git history and asset directories behind. Check patches, source headers and fixtures for embedded data before bringing them over.
2. Draw from measured geometry and observed behavior. Never package original pixels, masks, glyph atlases, fonts, sounds or other Apple resources, including resized, traced, encoded or converted copies. Use the original replay only on the comparison side of a test.
3. Before the first import, add a staged-file check and run the same policy in CI across incoming commits. Check paths, file contents, known reference hashes and the provenance of new artwork. Inspect embedded payloads and unpacked packages. Reject unreviewed imports. Test the checks with synthetic fixtures. The existing [ignore rule](../.gitignore) covers local scratch files only.
4. Verify a clean build and a normal session with all private reference paths unavailable. Separately run the local Tiger comparisons against that exact package. If a reference is unavailable, leave the comparison open.

## Control ownership and behavior workflow

Follow the [AquaOS AppKit ownership and stock-control workflow](../../aquaos/docs/tiger.md) for every control family. The procedural fitting tool qualifies the drawing component. Complete control fidelity also requires the shared implementation to own the decisions that determine interaction, layout, state, commands and system-service behavior throughout a control's lifetime.

For each role, trace and replay the original Tiger constructor, setters, drawing routines, responders, input paths, delegate calls and service entry points before production changes. Trace the equivalent normal GTK 2, GTK 3, GTK 4 and Qt Widgets APIs, alongside the existing GNUstep AppKit path. Determine the stock behavior from Tiger, including features the original control deliberately omits. Record applicable cases, evidenced absences and outstanding routes. Preserve app-owned content, explicit constraints, models, custom menus, bindings, formatters, delegates and handlers.

| Aspect | What the shared implementation must own and verify |
| --- | --- |
| Construction and lifetime | Default attributes, size and style, setters, measurement before allocation, baseline, actual allocated geometry, clipping, resize, destruction, remapping, scale and appearance changes. |
| Visual states | Idle, hover where applicable, pressed, disabled, inactive, highlighted, selected, default, focused, animated and mixed states. Compare transitions, damage, stacking, caption, focus ring and compositing. |
| Focus and keyboard | First-responder eligibility, Tab/Shift+Tab traversal, full and restricted keyboard access, focus loss and restoration, Space, Return, Escape, arrow keys, default promotion/demotion, key equivalents and control-level shortcuts as applicable. |
| Pointer and actions | Hit testing, click/hold, drag out and back, cancellation, release, repeat and double-click where applicable. Trace state changes, held-frame submission, binding and target/action delivery, timing, disabled guards, re-entry and callback-driven destruction. |
| Context menus and commands | Original stock menu items or their evidenced absence, app-supplied menu precedence, command validation, placement, tracking, keyboard/menu dispatch, dismissal and focus restoration. Use the shared AppKit menu and responder chain. Preserve application-defined commands and desktop-wide shortcut ownership. |
| Accessibility and inherited services | Role, name/title, enabled/focused/selected state, value or ranges, supported actions, mutability, and change notifications. Exercise real accessibility clients through their toolkit adapters. Include cursor feedback, tooltips and redraw timing where inherited. |
| Editing services | For editable controls, insertion and selection geometry, scrolling to the caret, validation, commit/cancel, undo/redo, clipboard, drag and drop, input-method composition and candidate placement, secure masking and accessibility text ranges. |

Each normal stock constructor, pointer path, keyboard activation, programmatic activation and accessibility action should use the same shared control decisions. The toolkit adapter translates input, supplies application state and drawing destinations, and delivers the resulting state and callbacks through its normal interfaces. Trace ownership through the installed call paths. Fix a divergence at its first incorrect decision. A fallback to toolkit defaults for an applicable stock decision remains an open translation. Explicit application overrides retain their documented behavior.

### Required sequence for every control

1. **Analyze Tiger and define the contract.** Select a control role and identify its normal constructor, defaults, state setters, ownership boundaries, input and system-service entry points. Use the original static analysis and registered replay to establish each aspect in the table above, including absent features. Compare the native AppKit entry points with the relevant GNUstep, GTK and Qt stock routes. Record the expected results, transitions, timing and application callbacks in a role-specific qualification recipe.
2. **Run the original gates before edits.** Register the reference cases and replay tasks, pin their inputs and run all affected original gates. Record the expected geometry and reference frames as well as focus, values, actions, context menus, accessibility properties, notifications and event sequences. Extend the original replay when a behavior or state has inadequate evidence.
3. **Implement one shared control.** Use the [drawing fitter](#procedural-drawing-and-verification-workflow) for the visual parameters, and implement the derived behavior and service rules in shared AppKit. Connect every applicable normal toolkit entry point. Measure stock defaults before allocation, preserve application overrides, and route all relevant activation sources to the same state and action service. Maintain separate tests for native AppKit and the normal toolkit adapters.
4. **Qualify 1× first.** Exercise ordinary widget constructors, natural sizing and constrained layouts. Compare complete pixels for each relevant state, and execute pointer, keyboard, focus, programmatic, menu and accessibility scenarios against the original reference contract. Verify event and callback ordering, real action counts, disabled guards, bindings and app-provided callbacks. Confirm the actual shared code path for each stock decision.
5. **Qualify the scaled and live controls.** Repeat applicable paint, layout, focus, hit-testing and interaction checks at 100%, 125%, 150%, 175% and 200%, including a return to 100%, scale changes while open and both appearance-switch directions. Keep the same control instances, and record backing scale, focus, state, and model preservation. Check accessibility operations, menus, tooltips and any other coordinate-dependent service at the actual device density.
6. **Qualify the cumulative installation.** Exercise representative unmodified applications and the full cumulative gallery through the [normal preview workflow](#one-preview-and-one-release). Run the registered automated checks against the exact delivered package, inspect the visible result and exercise ordinary interactions. Record original replay IDs, normal API routes, control role, state, toolkit, scale, installed traces, screenshots and manifest hashes. A control family is complete when its applicable visual, behavioral, accessibility and ownership checks pass together. Preserve failed, missing and fallback cases as open.

A pixel match establishes the sampled frame's appearance. Behavioral traces and normal toolkit paths independently establish control ownership. The same qualification sequence applies to subsequent control families.

### Ordinary push-button service reference

The relocated `ordinary-push-button-services-reference` replay verifies the following original Intel Tiger behavior. AquaOS's installed activation repair and its outstanding focus, disabled-caption and direct fractional-backing differences provide additional migration evidence.

- **Focus and keyboard.** The ordinary enabled rounded button participates in full keyboard access and skips restricted traversal. Disabled buttons skip traversal. Promotion to the default installs Return, and demotion clears it. Default and focused state are distinct. Check Space, Return, Escape, traversal and the exact held/focus repaint in normal windows.
- **Accessibility.** The ordinary momentary button exposes `AXButton`, title, enabled state and `AXPress`. It exposes no writable `AXValue`. A supplied menu adds `AXShowMenu`. Disabled Press is guarded. Verify the corresponding roles, actions, enabled state and callbacks with actual AT-SPI clients on the GTK and Qt paths and native accessibility on AppKit.
- **Context menu and tooltip.** The stock context menu is empty. The app's cell menu takes precedence over its view menu. Preserve the supplied menu, selection, keyboard invocation and dismissal behavior. Tooltip set, get and clear use the inherited view service. The ordinary action selector passes command validation.
- **Action and state.** Accessibility Press and `performClick:` issue the held draw and state update, flush, notify bindings, dispatch the application's action while held, wait and draw the released state. Disabled activation delivers no action. Verify ordinary pointer and keyboard initiation separately. Route GTK's normal widget activation and Qt's stock button activation through the same shared service while preserving explicit application signal emission and handlers. Assert one callback for each accepted activation and zero for cancellation or disabled activation.

These are original reference results. The Cancel fitting pilot qualifies the idle appearance only. The corresponding installed behavior and service paths must pass independently on the final NEXTSPACE package.

### Automated fitting and control qualification

The [fit-control.py qualification runner](../Tests/Tiger/fit-control.py) orchestrates the per-control sequence, retaining its deterministic numerical fitting stages. The Cancel recipe registers the eight original Tiger gates, host raster and metrics tests, and the applicable normal widget operations at each scale. The [qualification module](../Tests/Tiger/Fitting/qualification.py) checks the original service assertions and assembles the required route matrix. The [installed driver](../Tests/Tiger/Fitting/installed.py) opens the existing normal review workflow and exercises the [ordinary GNUstep, GTK and Qt button fixtures](../Tests/Tiger/Fitting/probes/) through the real desktop seat, toolkit APIs and AT-SPI. The [guest test driver](../Tests/Tiger/Fitting/guest_cancel.py) records state, inputs, action counts, actual backing scales, accessibility and native captures. Extend the role-specific recipes and fixtures as new controls are implemented.

Close the Cancel review with `fit-control.py finalize-review` after inspecting the actual desktop and recording exploratory observations, native screenshot checksums and a clean teardown. Supply the prior original replay and fit receipt, the exact installed qualification receipt, the held/disabled/focused fit receipt and the exploratory review JSON. The tool verifies the published archive and sidecar, revalidates the original pins and fitted parameter files, reruns the host checks, expands the required toolkit matrix and verifies the screenshot and cleanup evidence. A source-only refresh may also supply `--previous-installed` and `--previous-package`. Earlier observations count only if their exact archive and installed runtime manifest match every file of the current runtime, with the current package itself reviewed through the normal launcher. New observations supersede the rerun toolkit's earlier routes. Any missing or failed route leaves the overall result open or failed.

| Qualification | What the tool can automate |
| --- | --- |
| Original reference | Prepare pinned screenshot and backdrop fixtures, hash original inputs, run registered read-only replays, validate their verdicts and collect original state, geometry, timing and service traces. Static analysis establishes the contract and identifies new replay cases. |
| Drawing, sizing and scale | **Already automated for the idle regular Cancel pilot.** Fit parameters, compile C, compare actual 1× pixels, reconstruct fractional-scale logical pixels, measure native contrast, generate images and verify identical rebuild output. Extend the recipes and native probes to all applicable states, sizes, captions, palettes, backing colors and physical origins. Compare measured preferred size, allocated bounds, baselines, hit and clipping geometry with the reference. |
| Focus, keyboard and state | Drive an ordinary live widget with Tab, Shift+Tab, Space, Return, Escape and role-specific keys. Query the actual responder, default state, focused accessibility object, key equivalent and relevant values after each event. Compare focus frames, state transitions, shortcut effects, action counts and event order with the expected trace. |
| Pointer, timing and lifetime | Drive first/repeated clicks, hold, drag out and back, release, cancellation, and applicable repeat gestures. Capture frames around events, inspect hit regions, held feedback and ordered callbacks, and verify disabled guards and re-entrant/destroyed or remapped widgets. Use the normal application event path and explicit programmatic activation cases. |
| Context menus and tooltips | Assert stock items or evidenced absence, app menu precedence, command availability, actual menu placement and highlight, mouse/key selection, dismissal, restored focus, callback count, tooltip show/hide and set/get/clear behavior. Query the real menu and accessibility objects as well as comparing the frame. |
| Accessibility | Query actual toolkit-accessible roles, names, states, values, ranges, mutability, action lists and notifications. Invoke actions through real accessibility clients such as AT-SPI and check resulting shared state and exactly-once application callbacks. Test disabled and inactive cases and any supported menu or editable-text actions. |
| Editing services | For applicable controls, send real text and editing inputs, select ranges, invoke commands, use the clipboard, undo/redo, drag/drop and input-method fixtures. Assert text, caret/selection, viewport, validation, data transfer, notifications, masking and focus. Extend the original replay and normal widget fixtures for each role. |
| Installation and regression | Run the registered native and installed tests, verify mapped providers and package/binary hashes, drive density and theme round trips, capture screenshots and traces, and aggregate the required routes for the current recipe. Use the [stock-control coverage checklist](../Tests/Tiger/stock-controls.py) when expanding to additional roles. Run GUI workloads through the established single-preview workflow, serially with cleanup receipts. |

Use a machine-readable recipe to describe the original replay IDs, control role and stock constructors, states, geometry and constraints, input steps, expected responder and model state, ordered callbacks and notifications, accessibility properties/actions, menu and command expectations, expected reference images, toolkits, display densities and fixture IDs. The output should link each assertion and capture to the exact source and package manifest. Use the role-specific numerical fitter for visual parameters and deterministic assertions for behavior. Avoid changing interaction rules based on screenshot optimization.

Run the complete qualification with the same Python environment used by the drawing fitter.

```sh
export PYTHONPATH="$PWD/.build/tiger/optimizer-pilot/deps:$PWD/.build/tiger/pixel-fit-pilot/scipy-deps"
export OPENBLAS_NUM_THREADS=1
/usr/bin/python3 -B Tests/Tiger/fit-control.py self-test
/usr/bin/python3 -B Tests/Tiger/fit-control.py qualify \
  --output .build/tiger/fitting/cancel-qualification \
  --verify-accepted --installed --wait-preview-seconds 900
```

The first command checks that missing routes, failed assertions and missing exploratory review cannot pass the qualification matrix. The second runs the registered original gates before the fit, checks the host implementation, prepares the pinned screenshot, regenerates the independent parameters, and exercises the installed widgets sequentially through `Review.command`. To resume an interrupted installed run in the same output directory, add `--reuse-fit --resume-installed`. The tool rechecks the pinned original replay receipts and re-renders the fitted runtime before resuming. It waits for any active review's cleanup instead of closing that session. If another task owns the VM through multiple builds or reviews, wait for its explicit release before invoking installed qualification. The tool uses the latest published archive after the shared VM becomes available.

The installed checks cover construction, pointer tracking, focus and keyboard actions, programmatic activation, the real accessibility bus, focus notifications, default Return, app context menus, tooltip transitions, hide/show and live theme restoration at the applicable densities. The native TextEdit test opens an actual edited document, exercises the close confirmation's pointer and Escape routes at all five densities, and checks the original file and unsaved model. The Mousepad Go To → Cancel test uses the installed application or the original distribution packages extracted privately for the review, with the package hashes recorded. Editable text services belong to the applicable editable controls and remain part of their own recipes. The Cancel recipe records the absence of a writable accessible value and editor in the original momentary button.

Automation emits `qualification-receipt.json`, original and host logs, the fitted receipt and native snapshots, plus installed per-toolkit operation traces, screenshots, package hashes and cleanup receipts. Results are `passed`, `failed` or `open`, with evidenced original absences recorded separately. A fitter receipt establishes the independent renderer result. An older installed control may still fail its original pixel or behavior comparison, so its successful operations cannot qualify an uninstalled fitted renderer. Missing toolkits, unavailable applications, untraced shared ownership, missing accessibility notifications and unsupported routes remain visible in the matrix. No route passes from an assumed default or a successful exit alone.

Static analysis and the interpretation of original behavior remain engineering tasks. Scripted tests check the documented contract and can detect specific regressions. The agent also performs native visual review at every density, ordinary real-application interaction and exploratory testing for defects outside the fixtures. Tiger's higher-density appearance has no native reference screenshot, so the original 1× equality, logical reconstruction and native quality assessment retain their respective meanings.

#### Cancel verification of the automated workflow (initial baseline)

The original eight replays and both host C checks passed. The fitter regenerated the accepted native pixels at all five densities, with zero differing original pixels at 100% and zero differing logical reconstruction pixels at 125–200%. The installed runner opened the ordinary desktop and measured all six density cases through GNUstep, GTK 3, GTK 4 and Qt Widgets. All 24 measured client backing sizes and 24 pointer trials passed. The GNUstep tests also passed full and restricted keyboard access, ordinary Tab and reverse Tab, Space activation and preference restoration at all six densities. GTK 2 development files and Mousepad were unavailable in this guest.

The installed comparison against the exact published package `8f94179550b94bb0…` reported 1,900 differing pixels out of 4,080 for the ordinary 100% Cancel button. Mouse activation of Cancel in TextEdit preserved its unsaved document at 100% and 200%. Escape closed the edited document at both densities, an important behavioral failure. Other unresolved differences include default Return, accessible activation and application context menus. The numerical renderer succeeded offline. This package's full control qualification remains failed.

The initial combined verification receipt references five clean sessions using the same manifest and Aqua binary and contains 279 observations across 347 required routes (135 passed, 75 failed and 137 open). It includes targeted retries of the Qt fixture, native display placement, keyboard-access settings and actual TextEdit dialog. The initial evidence is in `.build/tiger/fitting/cancel-qualification-offline/`.

#### Installed fitted-renderer integration

The production C renderer now draws the standard idle Cancel face and its independently fitted caption through the shared AppKit theme. Both the native 170-level backing and the embedded 168-level backing have a zero-pixel 1× comparison against the pinned original replay. The deterministic reconstructed outputs preserve the corresponding 1× anchor exactly at all five densities. The installed comparison must measure the physical framebuffer and the actual widget allocation, including the compositor viewport crop and the texture's separately rounded origin. The tool retains the raw crop, original screenshot, device pixel diff and logical reconstruction numbers.

Candidate four (`9043652cc3135cd34dd7a5d6f522c03414a471f9a4127869f8cfa9ede677271e`) passed its package and asset manifests. Native AppKit captures made before the accessible-menu lifecycle defect show exact device-resolution equality to the independent renderer at 125%, 150%, 175%, 200% and after returning to 100%. GTK 3's ordinary idle button matched at every density, including the actual Tiger 1× comparison. Qt's corresponding captures also match at every density after accounting for the separate rounded Qt widget origin and offscreen image margin. GTK 4 still had native-device interpolation at 125% and 175%. The next source revision changes the texture allocation to its actual physical size; it requires a new packaged review.

The fourth installed review passed the original TextEdit close-confirmation pointer and Escape routes at every density, the unmodified distribution Mousepad application's Cancel route at every density, native accessible Press and focus notifications, and shared AppKit rendering and action dispatch traces in the four available toolkits. The review did not pass the complete contract. A native accessibility-opened menu remained on screen after selection and obstructed subsequent interactions. Remaining issues include GTK 3 and Qt accessibility service details, restricted focus behavior, GTK 4 context accessibility, tooltip behavior, and a GTK 3 appearance round trip. GTK 2 remains unqualified because the desktop has no Xwayland backend and the guest has no GTK 2 toolkit. The held 1× Cancel comparison also remains different from the original. The revised recipe adds direct per-density framebuffer evidence and external native focus-notification checks. The latest installed receipt has 239 passed, 36 failed and 114 open required routes when evaluated against that 389-route matrix. The evidence and clean teardown are in `.build/tiger/integration/installed/attempt-20261221-183529-85c689/`.

The integrated neutral-panel calibration is reproducible using the same fitting command. It prepares the original 1× evaluation on the two measured neutral backings, solves the remaining integer alpha and color intervals with the independent cap and fill basis, recompiles the C renderer, and requires byte-identical native output to the integrated profiles at all five densities.

```sh
/usr/bin/python3 -B Tests/Tiger/fit-control.py fit-backings \
  --seed .build/tiger/fitting/cancel-qualification-offline/fitted/bezel-fit.json \
  --output .build/tiger/integration/reusable-neutral
```

Both neutral profiles passed this regeneration, including their five native hashes, 100% original reference comparison and scaled logical reconstruction. The receipt is `.build/tiger/integration/reusable-neutral/neutral-fit-receipt.json`. The original replay and the numerical optimizer remain development-time tools.

The held-state fitting command derives the original cap-and-fill color intervals and caption coverage from the same pinned replay. It fits the independent vector caption, continuous RGB basis and smooth high-density lighting prior, recompiles the deterministic C renderer, and verifies the actual 1× color pixels and fractional reconstruction independently for both neutral backings.

```sh
/usr/bin/python3 -B Tests/Tiger/fit-control.py fit-held \
  --caption-seed .build/tiger/fitting/cancel-qualification-offline/fitted/caption-fit.json \
  --neutral-receipt .build/tiger/integration/reusable-neutral/neutral-fit-receipt.json \
  --output .build/tiger/integration/reusable-held
```

The regenerated held-state profile passed all ten backing/density combinations and reproduced the integrated C raster byte-for-byte. The receipt is `.build/tiger/integration/reusable-held/held-fit-receipt.json`. The installed workflow now includes separate held-frame and idle-frame pixel assertions, a real pointer hold and release outside the hit region, with direct original comparisons at 100%.

The same state-fitting command also fits the disabled neutral palette and verifies its independent vector caption with the reference's disabled text blend. It uses a pinned disabled-face replay and includes disabled native frames in the five-density evaluation. The installed test disables the same Cancel instance, captures its visible frame, verifies zero callbacks from a click and restores its enabled state.

The combined regeneration in `.build/tiger/integration/reusable-states/held-fit-receipt.json` passed all twenty backing, state and density combinations, with byte-identical output to the integrated renderer. The GTK4 button accessibility patch adds Show Menu only when an ordinary button has an application-owned popover menu. The private 4.18.6 GTK4 rebuild retains the distribution library's 5,353 exported symbols, including Broadway, and is selected by the exact installed-library checksum.

The focused-face replay is now included in the same fitting command. It pins the original focus-ring and caption observations, fits the neutral backing and focused palette, and compiles the production C inputs again. The receipt `.build/tiger/integration/reusable-focus/held-fit-receipt.json` records all thirty held, disabled and focused state, backing and density combinations. Each independently regenerated image is byte-identical to the corresponding integrated native raster, and each logical reconstruction has zero differing pixels. The 100% comparisons are against the original Tiger replay. For the higher densities, the independent renderer provides the device-resolution expectation. The installed driver also enters focus through normal Tab navigation and captures that actual state in each toolkit. The 494-route matrix passes the fail-closed self-test.

The cumulative package `9ffcf3426def15c40721e9d7864395dd0a8fd3d64adce805a3579cb6fc3946c6` passed its manifest and asset gate and completed a clean normal installed review. All 398 required routes in GNUstep, GTK3, GTK4 and Qt Widgets passed. This includes idle, held, disabled and focused device captures at 100%, 125%, 150%, 175%, 200% and return to 100%, with zero differing device pixels against the independent renderer in every captured state. At 100%, each state also matches its actual Tiger reference. First pointer presses, cancellation, focus traversal, default Return, accessibility, menus, tooltips, lifetime, appearance round trips and the stock TextEdit and Mousepad workflows passed. The receipt and complete required matrix are in `.build/tiger/integration/installed/attempt-20261221-202653-616296/`. The native screenshot contact sheet is `.build/tiger/integration/native-cancel-candidate10.png`. GTK2's remaining 96 required routes are open, so the overall five-toolkit qualification is still incomplete.

GTK2 required a rootless Xwayland backend that the previous NEXTSPACE compositor did not provide. The adapted AquaOS window-policy implementation now uses the pinned wlroots Xwayland build, an X11 device-coordinate mapping and a shared AppKit GTK2 button adapter. The X11 root uses physical output extents, including at fractional scale, so pointer input cannot be clipped at a logical output boundary. GAIL and the AT-SPI bridge supply the ordinary accessible button. The package `d8a40a61b8675805948dfdd1bf91180a4001946f53517ddcb891735aeadf8668` passed all 96 required GTK2 routes, with zero differing device pixels in all 24 idle, held, disabled and focused captures and direct original comparisons at 100%. The exact normal installed evidence and clean teardown are in `.build/tiger/integration/xwayland-evaluation/installed/attempt-20261221-210928-9145aa/`. The full combined package still requires the complete five-toolkit regression.

#### Completed regular Cancel qualification

The final published package `7bf61d8b73d84abdcdd6c9ea2217bbc7b90ef78cc4cf6a99b8038b3cac4e9dec` passed the 8,758-entry package manifest and Tiger asset gate. The finalizer reports `passed` for all eight original Tiger replays, both host C checks, the reusable fitting and installed verification, and the exploratory review. Every one of the 494 required installed routes passed.

| Toolkit | Passed | Required |
| --- | ---: | ---: |
| GNUstep | 109 | 109 |
| GTK 2 | 96 | 96 |
| GTK 3 | 97 | 97 |
| GTK 4 | 96 | 96 |
| Qt Widgets | 96 | 96 |
| Total | 494 | 494 |

The actual device framebuffer matches the independent deterministic renderer in all four regular states (idle, held, disabled and focused) at 100%, 125%, 150%, 175%, 200% and return to 100%. The direct Tiger 1× comparisons and logical reconstructions each have zero differing pixels. The higher-density device comparisons use the fitted C renderer as the expectation. Default promotion and keyboard activation passed as behavior checks. The Xwayland qualification covers the preview's single output.

The four foreign toolkits passed on archive `f16606b0a094860023d8803e0fe7a1fec1997bde333010311c9727286a49fde5`. The final archive changed only qualification sources and documentation. Its complete runtime and execution inputs match the prior archive, with installed runtime manifest `c2b5008f6452d4c730901a185943e7bca8b603af637cc2171d39114cb9f70284`. All 109 GNUstep routes and both real-application workflows were rerun on the final archive. The finalizer verified both archives, runtime identity, exact source-only differences and clean teardown before merging their observations. The separate ordinary desktop review also opened the final archive, switched Appearance through the real UI and exercised repeated TextEdit Close, pointer Cancel and Escape, including an open-document change to 200%. The original mode and density were restored and cleanup passed.

Evidence under `.build/tiger/integration/`:

- `final-qualification/qualification-receipt.json` records the complete passed qualification, including the original, fitting, host, installed and exploratory evidence.
- `installed/attempt-20261221-213221-9d8766/` and `installed/attempt-20261221-211643-6d3ddd/` retain the native frames, pixel differences, service traces and cleanup receipts.
- `native-cancel-final.png` shows the four states at their five actual device resolutions.
- `exploratory/` retains the real TextEdit alert screenshots, manual observations, runtime identity and cleanup receipt.

This closes the regular Cancel recipe. Additional push-button sizes, captions, default-pulse graphics and other roles retain their own qualification requirements.

## Procedural drawing and verification workflow

Use this sequence for each control. The ordinary idle Cancel button pilot established a repeatable deterministic renderer and pixel verification method at all five display densities. Extend it across the control's sizes, states and toolkits before qualifying its installed implementation.

1. **Establish the original reference.** Replay the pinned Intel Tiger binary and inspect the relevant drawing and layout routines. Measure the original screenshot at native 1× with identical control allocation, state, focus, animation phase and backdrop. Record the capture, pixel format, rectangle and hashes. Determine cap and stretch geometry, layer order, typography, clipping and compositing. Keep Apple binaries, pixels and extracted resources in the private reference harness.
2. **Draw independently.** Reuse the applicable AquaOS geometry, sizing and compositing logic. Implement analytic shapes, cap/fill geometry, coverage, lighting, shadow and independently licensed glyph outlines in C. Evaluate them in logical coordinates at the actual physical pixel positions with deterministic area integration and quantization. Keep parameters shared across widths and states wherever the original uses shared geometry. Audit the source and headers for embedded original resources.
3. **Fit the parameters offline.** Use the [reusable fitting tool](../Tests/Tiger/fit-control.py) and a control-specific recipe. Use PyTorch on the development machine to optimize the independently authored geometry, shading and glyph contours against the actual 1× reference pixels. Include premultiplied color, alpha, composited output and edge gradients as appropriate. Constrain the geometry and stroke shapes. For RGB captions, measure each original glyph's evaluation coverage independently. Optimize the signed geometric area before clipping or quantizing coverage, using the independent font contours and a smooth deformation penalty. Validate the contour for crossings, remove small self-intersecting loops through vector geometry, and refit the area. Refine the remaining quantization error with an exact pixel comparison and bounded numerical optimization, such as SciPy interval refinement of analytic coefficients. Record seeds, constraints, optimizer settings, chosen parameter values and results. Benchmark using the same reference and error tolerance. Keep PyTorch and the reference data out of the runtime.
4. **Prove and freeze the 1× result.** Build the C implementation and compare the actual quantized full-color raster, including the caption, bezel, edges and shadow, against the original screenshot. Require zero differing pixels and zero maximum channel error. Preserve this equality during all subsequent refinements. Test other supported sizes, states, captions and backing colors to expose overfitting.
5. **Render at native density.** Evaluate the continuous cap, fill, shadow and contours directly at 125%, 150%, 175% and 200%, using the actual physical bounds and fractional origin. Tune coverage, contour width, specular highlights, local contrast and optical glyph hinting. Preserve dark rim and light reflection separation, lower outline contrast, text stroke weight and smooth shadow falloff. Compare before and after at actual device sizes and under equal magnification. Reject visible softness, halos, seams, clipped edges, or inconsistent stroke and shadow widths even when the logical comparison is exact.
6. **Verify scaling honestly.** Tiger's original screenshot establishes direct pixel equality at 100%. At integer multiples, require the physical area-average back to 1× to match exactly. Fractional grids can straddle logical pixel boundaries, so an exact ordinary box average may be mathematically infeasible. Use the model-relative reconstruction below to check consistency with the exact 1× raster, and record the ordinary box comparison too. Native higher-density visual fidelity depends on the geometry, optical quality and actual native renders. Original higher-density Tiger ground truth is unavailable.
7. **Make the result reproducible.** Save the final C sources and analytic parameters, reviewed fitting scripts, input hashes, exact build and verification commands, toolchain versions and result receipts. Rebuild from those frozen inputs in isolation and compare the native bytes at every density. Repeat on a generated backdrop and on the supported host/guest runtimes. Retain native PNGs, reference and reconstruction images, full pixel-difference images and contrast measurements. Report the scope and any failed or missing comparisons. Qualify the exact packaged control through the [normal preview](#one-preview-and-one-release) before declaring installed fidelity.

### Fractional reconstruction

For rational scale `p/q`, construct the overlap matrices from exact device and logical pixel boundaries. Let `U` map logical samples to device-pixel area averages, and let `R = (UᵀU)⁻¹Uᵀ` be its left inverse for each axis. Draw a quantized visual baseline `B_s` at the requested scale and its unquantized counterpart `B_1` at 1×. For the actual native raster `N`, recover logical values as `B_1 + R_y (N − B_s) R_xᵀ`, then clamp and round to the output precision. Preserve constant, fully saturated physical footprints. The pilot calibrates independent `p×p` device blocks to their `q×q` logical regions using the C renderer's own exact 1× raster as the anchor. The original screenshot is used in verification only.

Record both the reconstruction error and the ordinary physical box-average error. The reconstruction depends on the renderer's baseline, so its zero-difference result proves consistency with that renderer and the 1× anchor. Native contrast and sharpness need their own measured and visual checks. Report all three quantities separately.

### One reusable AppKit control workflow

Every AppKit control uses the same [fitting tool](../Tests/Tiger/fit-control.py) and [pipeline](../Tests/Tiger/Fitting/pipeline.py). The recipe identifies the original reference, independent geometry model, parameter seeds, cases, and required behavior. Control-specific adapters supply original measurements, model geometry, and actual installed probes. They do not own the fitting workflow, scaling verification, result aggregation, or release gates.

Each recipe uses this common contract.

| Input | Purpose |
| --- | --- |
| `reference_adapter` and `reference` | Replay the actual original control and record the native RGB screenshot, backdrop, state and hashed evaluation arrays. |
| `model_adapter` and `model` | Fit the independently drawn geometry and return a deterministic renderer with the actual logical allocation and a native rational-density entry point. |
| `phase_steps`, `expected_animation_sha256` | Register a discrete animation sequence, pin every native-density phase matrix, and verify the original logical reference for every phase. |
| `input_sha256` and `parameter_seeds` | Pin model sources and independent numerical parameter seeds. |
| `cases` | Register every required size, appearance, state, caption and exterior layer; each case declares its allocation and pinned reference. A case can override the common model and reference adapters. The tool runs the identical sequence for each case. |
| `export_adapter` | Assemble generated parameters for a model into its deterministic runtime source. The shared pipeline groups cases by exporter and pins every distinct export in one fitting receipt. |
| `expected_native_sha256` | Pin the approved native raster at each device density after the direct 1× comparison and native visual review pass. |
| `qualification` and `installed_adapter` | Register original behavior replays, host probes, installed toolkit and service operations, and the adapter that measures the actual installed control. |

The shared [vector-caption solver](../Tests/Tiger/Fitting/vector_caption.py) fits independently licensed outlines using signed area and geometric loop removal. When a measured positive-coverage pixel falls outside an independent contour, the solver introduces a smooth geometric displacement toward that residual and refits the complete glyph. It removes any resulting small loops, checks contour simplicity again, and tests the actual quantized C raster. The [caption adapter](../Tests/Tiger/Fitting/caption_model.py) exports native vector model descriptors from this solver. The [focus adapter](../Tests/Tiger/Fitting/focus_model.py) fits the entire exterior allocation around a registered control renderer. It reuses the [quantization-aware coefficient solver](../Tests/Tiger/Fitting/coefficients.py) for continuous optical fields. The caption and focus renderers share the [native layer rasterizer](../Libraries/NativeUI/Tiger/Fitted/hidpi/LayerRaster.c) for area integration and canonical rational scales. A model may use these primitives or supply other applicable independent geometry parameters.

The [rounded-control model](../Tests/Tiger/Fitting/rounded_layers.py) fits the continuous premultiplied color and coverage fields independently. Measure the original captured composite and use the original binary replay for coverage, caption and animation endpoints. The recipe can register a different neutral substrate for original replay and installed comparison, preserving the separately pinned photographed composite. When the original screenshot contains an external occlusion such as the pointer, register its precise rectangle and pin the untouched capture. Only omit occluded pixels proven to lie outside the original coverage and caption. Restore their measured background for the visual evaluation.

For an animated role, register its original states and measured pulse sequence with the same cases, exporters and native verification pipeline. The [native rounded layer](../Libraries/NativeUI/Tiger/Fitted/RoundedLayer.c) caches independently drawn endpoint frames for the logical allocation and measured backing. Evaluate subsequent phases with deterministic premultiplied interpolation, original compositing, and integral correction at the actual device density. The common pipeline verifies every animation step, ordinary integer-scale area averages, fractional reconstruction, repeatability and equivalent scale fractions. Capture real animation frames through the installed preview and require an exact match to one of the registered native phase rasters. Exercise pause during another control's tracking, held feedback, release, keyboard activation, focus, accessibility and cancellation using the actual control. Record exact original replay comparisons for the matched 1× backing and keep native phase evidence for higher densities.

When an effect is painted over a changing face, isolate its coverage and premultiplied color using original replays on black and white backings. Fit the effect to the independently drawn geometry. The rounded-layer focus implementation fits a small contour convolution, with no extracted masks in the runtime. Composite the effect before the independently drawn caption. Register disabled text intensity, focused animation, focused tracking, focus loss and stable disabled faces as separate measured states of the same model. The installed verifier uses the recipe's animation and stable-state registrations to compare each complete physical allocation. Establish the reference allocation before the window is shown and wait for the actual client backing after every density transition.

Register compact allocations imposed by existing applications using a centered, measured reference rectangle where the original face fits that allocation. Run the same pixel, repeatability and scale-equivalence checks on it. For horizontal reflow, register the changed allocation and unchanged matching regions of the original. Map the fitted correction coordinates through the fixed caps and adjustable center so changing width preserves the original cap coverage. Confirm the actual application's control enters the fitted renderer during normal interaction, measure its native allocation, and compare the complete framebuffer region to the same deterministic renderer. This catches fixed-height controls, clipped exterior shadows and truncated focus outlines in existing alert panels as well as full-size fixture controls.

The pipeline validates all private reference and source hashes, regenerates the model, evaluates the direct 1× screenshot, checks actual device allocations and repeatability at all five scales, compares equivalent rational representations of each density, tests a generated backdrop, and writes the same receipt and PNG evidence for every case. Equivalent densities must produce identical device bytes. The common installed tooling waits for the compositor to confirm the new native backing before measuring physical pixels. Project the separately rounded client-buffer position through the compositor's viewport into the physical output, including the frame and viewport offsets. Measure the actual caption rectangle separately and measure the focus allocation including every exterior pixel; the focus crop can extend beyond the control's hit rectangle. Capture each registered state, perform ordinary keyboard focus entry, repeated activation and loss, compare the complete post-focus surface to its earlier unfocused state, and verify the same device region after returning to 100%. A focus state change must invalidate its entire drawing allocation even when it extends outside the hit rectangle. Use the same native layer comparison and original backing checks for every registered region. The [regular checkbox recipe](../Tests/Tiger/Fitting/checkbox.json) registers ten indicator states, the original Find-panel caption, both full focused surfaces and the corresponding installed capture and focus-loss checks. This is a single fitting and qualification batch. The qualification receipt binds all fitted exports, installed runtime identity, original behavior, state restoration and exploratory review. Missing registrations or absent installed evidence leave the gate open.

From the project root, point the tool at the control recipe. The commands are identical for every model and control.

```sh
export PYTHONPATH="$PWD/.build/tiger/optimizer-pilot/deps:$PWD/.build/tiger/pixel-fit-pilot/scipy-deps"
export OPENBLAS_NUM_THREADS=1
# Match the interpreter to the installed development dependencies (Python 3.9 on this Mac).
runner=/usr/bin/python3
case_file=Tests/Tiger/Fitting/cancel.json
"$runner" -B Tests/Tiger/fit-control.py prepare \
  --case "$case_file" --output .build/tiger/fitting/control-reference.npz
"$runner" -B Tests/Tiger/fit-control.py fit \
  --case "$case_file" --reference .build/tiger/fitting/control-reference.npz \
  --output .build/tiger/fitting/control-fit --verify-accepted
"$runner" -B Tests/Tiger/fit-control.py qualify \
  --case "$case_file" --reference .build/tiger/fitting/control-reference.npz \
  --output .build/tiger/fitting/control-qualification --installed
```

A control can combine several independent reference adapters in a single recipe. The preparation command runs each adapter in a private import namespace and checks every registered reference hash before merging the state measurements. This prevents the original replay harnesses from colliding on module names. Register the indicator shape, caption, focus allocation and corresponding shared exporters in the same case list, then use these exact commands for both generation and installed qualification. The [radio recipe](../Tests/Tiger/Fitting/radio.json) exercises circular indicators, selected and unselected states on calibrated backings, native group input and two independently fitted captions through the same pipeline and C layer rasterizers as the checkbox.

When adjacent drawing allocations intersect, compare the complete composed device surface using the independently generated layers in actual paint order. Also compare each layer with its corresponding original reference using the visible extent of that layer. In the reference caption replay, preserve the original absolute advances and the sequential rounding of overlapping glyphs. Resolve intersections in fitted vector outlines by splitting their independently generated polygon edges at the intersections while preserving signed area, then recheck original pixels, native density and contour integrity. These shared changes apply across controls and labels.

Use `--full-fit` when fitting from independent starting geometry instead of qualified parameter seeds. The recipe can register multiple cases and the tool prepares and fits them in one invocation. Use `--verify-accepted` after pinning the visually qualified native hashes. A new model without accepted hashes must first pass exact 1× and scaling checks and receive native visual review before those hashes are recorded. Close the installed exploratory gate with `finalize-review`, using the exact fitting, package, service trace and review receipts. No control may pass from offline pixels alone.

The [Cancel](../Tests/Tiger/Fitting/cancel.json) and [Save](../Tests/Tiger/Fitting/save.json) recipes now use the identical rounded-button reference adapter, independent cap/fill model sources, vector and coefficient optimizers, and pipeline. They differ in the measured state, allocation, caption and qualified independent parameters. A single multi-case execution regenerated both with zero differing original pixels, identical accepted native hashes at every density, and zero logical reconstruction differences. The model contract self-test also exercises two synthetic non-button geometries without captions through the same generic runner.

The previously delivered regular Cancel renderer and its 494-route installed qualification are preserved as historical evidence in the [installed recipe](../Tests/Tiger/Fitting/fixtures/regular-cancel/installed-recipe.json). The common rounded-button model has its own offline native hashes. An installed qualification must bind the exact newly generated model to the delivery package before claiming the common model passes in normal applications. This requirement applies to every control family.

## Keep NEXTSPACE development independent

Use the current branch and follow [AGENTS.md](../AGENTS.md). The migration should work the same way whether or not anyone else is active.

- **Keep Tiger changes local.** Put Tiger-specific implementation and test files in `Libraries/gnustep/tiger-theme/`, `Libraries/NativeUI/Tiger/`, `Tests/Tiger/` and `docs/tiger/`. Keep integration edits to shared AppKit, adapters, Workspace and packaging small. Preserve existing APIs and NeXTSTEP defaults.
- **Limit Preferences edits to the switch.** Use one Theme selector in the existing Appearance pane with its search and regression tests. Use other panes as real test cases. Fix shared rendering and input in AppKit so a new pane using ordinary GNUstep controls picks up the active theme automatically.
- **Respect ongoing edits.** Check staged, unstaged and untracked changes before editing. Re-read shared files before applying a patch and review only the migration diff. If an edit overlaps active work, preserve it and continue on unaffected migration files until the overlap can be resolved. Avoid whole-tree formatting, resets, stashes and bulk staging.
- **Keep builds separate from source editing.** Use project-local scratch space under `.build/tiger/`. Take a snapshot of the inputs for each build so development can continue. Run builds, graphical tests and publishing in the shared [preview](#one-preview-and-one-release) one at a time.

## Appearance toggle

Use the existing **Appearance** entry. [PrefsController.m](../Applications/Preferences/PrefsController.m) already maps it to the [Font module](../Applications/Preferences/Modules/Font/Font.m). Place a single **Theme** selector above the font options, with one simple desktop illustration and a centered radio button and name for each theme. The row scrolls horizontally when its fixed-size previews exceed the viewport. Offer **NeXTSTEP** and **Tiger** in this milestone. Add Snow Leopard and other themes when implemented. Follow the [pane guide](System-Preferences-Pane-Development.md) and keep the existing `Font.preferences` bundle and on-demand loading.

Selecting a theme applies its implemented desktop and control behavior together. Selecting the current theme again is harmless. Keep the icon, native font inspector and saved font values. Add search terms for theme, shell, desktop appearance, NeXTSTEP and Tiger. Expose the selection and disabled states to keyboard and accessibility users.

### Session settings

Reuse [OSERequestSessionSettings](../Frameworks/SystemKit/OSESessionSettings.h) and Workspace's [nextspaceSettingsRequest:](../Applications/Workspace/WaylandWindowManager.m), as the [Desktop pane](../Applications/Preferences/Modules/Screen/DesktopPrefs.m) does. Proposed dictionaries are shown in JSON for readability. The existing client supplies the schema.

| Operation | Dictionary |
| --- | --- |
| Read current theme | `{"action":"theme"}` |
| Select Tiger | `{"action":"theme","theme":"tiger"}` |
| Return to NeXTSTEP | `{"action":"theme","theme":"nextstep"}` |
| Effective Tiger selection | `{"theme":"tiger","available":["nextstep","tiger"]}` |
| Effective NeXTSTEP selection | `{"theme":"nextstep","available":["nextstep","tiger"]}` |
| Unavailable or failed change | Return the retained theme and available choices with an error, e.g. `{"theme":"nextstep","available":["nextstep"],"error":"…"}` |

- **Workspace owns the session state.** Keep one selected theme identifier. Validate an installed theme and apply it in one operation. Read requests and repeated selections have no side effects. On failure, retain the previous selection and resources. On a successful change, post one session-scoped `NXTThemeDidChange` notification after completing the request. Observers re-read state on the next event-loop turn to avoid a nested call into Workspace.
- **Use the same identifier everywhere.** Keep the preview theme for this session, including Preferences relaunches. Start a fresh session on NeXTSTEP during early development and use the same identifier for persistence later. Apply it locally in Workspace and pass it to new clients before control creation. Reuse the session settings path for clients that start independently. Keep GNUstep and the desktop toolkit bridge in sync without making the GUI library depend on Preferences.
- **Appearance displays the effective theme.** Read on entry and after a change notification. Show the available themes. An older Workspace may return no reply. Disable switching in that case, keep fonts usable and retry on reopening. After a timeout re-read the effective theme. Leave global font defaults untouched.
- **Refresh the live interface.** Offer Tiger once its packaged push-button implementation is available. In each running client invalidate old measurements, cached artwork, timers, hit regions and focus damage. Lay out and redraw the affected views together. Switching back must resume the original NeXTSTEP drawing and input paths. Keep unimplemented roles on their existing paths.
- **Protect open work.** Complete or cancel any active tracking safely before changing the button implementation. Preserve windows, documents, unsaved edits, selection, keyboard focus and scroll position. A change of appearance must never fire an application action. Reopening a window or relaunching an app to see the new buttons counts as a failed live switch.

Exercise both themes, missing Tiger resources, unknown theme identifiers, an older service, failure, repeated clicks and a delayed reply with fixture responses. Extend the existing [Preferences tests](../Tests/Wayland/preferences.py) to cover search, tab order, keyboard activation, window sizing, Back and Show All. Use the real session for acceptance.

## What belongs where

**NEXTSPACE** is the project and installed system. **NeXTSTEP**, **Tiger** and future releases such as **Snow Leopard** are complete desktop themes. The active theme supplies visual resources, GNUstep drawing hooks and the appropriate desktop behavior. Workspace owns menu placement, Dock behavior, window policy and shortcuts. AppKit owns control behavior in applications.

| Shared once | Varies by theme |
| --- | --- |
| GNUstep AppKit classes, app-facing APIs, models, delegates and target/action | Metrics, painting, text layout, tracking, focus, animation and command behavior where the original differs |
| One Preferences host, pane controllers, service operations and settings storage | Control metrics and any genuinely different view composition |
| App identities, window inventory, launching, activation, minimize/restore and preview transport | Dock layout, grouping rules, magnification, collapse and hiding |
| App menu commands, shortcuts and dispatch | Detached menus or global bar, focus return and navigation |
| wlroots compositor, session, outputs, clipboard and input infrastructure | Frame artwork, window buttons, work areas and applicable window interactions |

Use `nextstep` and `tiger` as the initial theme identifiers. Keep shared shell code in Workspace and organize genuinely different behavior by theme. There is one shell process. Introduce shared Aqua behavior for later Mac OS X themes when the implementation has a real second consumer.

The existing [nextspace-theme](../Libraries/gnustep/nextspace-theme/) builds `NextSpace.theme` and implements the built-in `nextstep` choice. Use `Libraries/gnustep/tiger-theme/` for `Tiger.theme` and `Libraries/NativeUI/Tiger/` for Tiger rendering code. Extend the existing theme hooks and settings service to select by identifier. Direct dispatch for the two current themes is sufficient. Keep public NEXTSPACE paths and VM identity stable.

## Recover the AquaOS baseline

Treat `../aquaos` as a read-only source. During planning the base revisions were `e69b382` there and `e0fbd027` here. Neither revision describes the complete working files. Recheck both before importing.

1. Record the full revisions, staged and unstaged changes, untracked paths, relevant ignored inputs, source checksums and accepted release manifests. Compare the current sources with the inputs of the last accepted build. Keep later experiments distinct. Recheck source hashes after copying in case another conversation changed them.
2. Inventory dependencies from the build recipes, task registry, fixture imports and release input lists. Include the untracked stock-control harness and button-action patches. Some runnable verifiers live under ignored `.aqua-tab-input/` alongside generated results. Recover their source and dependencies deliberately.
3. Apply the [asset rules](#keep-apple-assets-out-of-git) before copying anything. Separate our own sources and assertions from local reference material. Check disk space first. Record original paths and hashes. Preserve the original project, media and VM state. Do not run old launchers, publishers or cleanup scripts against the sibling checkout.
4. Remove dependencies on sibling paths from migrated tasks. Resolve writes, temporary files, caches and symlinks inside this project. If any required operation would write outside NEXTSPACE, stop that operation for explicit approval under [AGENTS.md](../AGENTS.md). Test from a build with sibling lookup disabled.

| AquaOS input | Destination and treatment |
| --- | --- |
| `docs/tiger.md`, `docs/tiger-stock-controls.md`, relevant reports | `docs/tiger/`. Preserve the role order, reference methods, results and open gaps. Link private evidence by identifier and hash. Mark the old Qt shell, asset-backed rendering and separate preview instructions as historical. |
| `preview/tiger-task.py`, `stock-controls.py`, original replays, `tests/stock-controls/` and galleries | `Tests/Tiger/`. Preserve task names, checks, verifier isolation and negative tests. Separate runnable fixtures from private evidence. |
| ISO reader, translators, host includes and extraction tools in `preview/` | Reviewed reference tooling in `Tests/Tiger/Tools/`. Preserve the ability to replay original routines locally. Write generated reference C and extracted data only under `.build/tiger/`. Record tool versions, flags and required asset timestamps. |
| `desktop/appkit_provider.c`, other AppKit sources and relevant `src/` headers | `Libraries/NativeUI/Tiger/`. Reuse our own C calculations, state handling and integration code after review. Replace dependencies on original resources with our own drawing. Keep translated reference routines in the local test setup. |
| `desktop/nextspace-*.patch` | Compare each change with current NEXTSPACE. Integrate the still-needed changes into their owning sources, with a test. Record superseded and deferred hunks. |
| Pinned GTK and Qt patches | Retain required toolkit patches in the package build with source hashes, ordering and regression checks. Keep support for unmodified Linux applications. |
| Qt desktop, Dock, menus, dialogs and `aquaos-session` | Use as behavioral references. Port missing behavior to existing Objective-C components. Keep the NEXTSPACE session and launcher. |

**Start with the ordinary push-button action repair.** Its local `.aqua-tab-input/ordinary-push-button-services/activation-repair/` contains `compiled-source-inputs.list`, source archives, receipts and a published manifest. The recorded manifest SHA-256 is `bc4016a0b943f1717079dec2ae657714b939a2fbdf2f524f4c695b151a9f257a`. Verify the artifacts and check for a newer accepted release. This receipt covers semantic activation. Focus compositing, disabled captions and some scaled backing paths remained open.

For Milestone 1, inventory each reusable component with its source hash, intended destination, dependencies and verification case. Bring over the reviewed measurement and input logic, adapter changes, original replay tools and regression tests needed by push buttons first. Inspect `desktop/appkit_button_scale.inc` carefully. Its geometry is useful, but its color calculations sample the original artwork. Reimplement that shading with our own drawing code. Track superseded and deferred work separately so later roles can reuse it without importing the old Qt desktop.

**Exit when** the local reference harness can locate the first button's required inputs by hash and run the original replays inside NEXTSPACE. Verify the product build has no dependency on those inputs. List dependencies still missing for later roles. Keep the old project intact through the entire migration.

## Bring up the native Tiger push button

1. **Reproduce before porting.** Confirm the Intel Tiger 10.4.5 build `8H1619`. Relocate the registered verifier and its imports, including the previously ignored replay helpers. Retain the read-only sandbox, task prerequisites, failure exit codes and checks against stale evidence. Update the role-table parser and paths together. Reject a missing original, a mismatched manifest and a substituted toolkit default in negative tests.
2. **Redraw and compare.** Follow the [procedural drawing and verification workflow](#procedural-drawing-and-verification-workflow) for each button size and state. Trace natural size, title placement, bezel, hit geometry, held frame, release and callback sequence. Replace Qt-specific first-party presentation and event plumbing with Objective-C. Use this same method throughout the desktop.
3. **Connect an ordinary GNUstep control.** Use a sibling `GSTheme` bundle for drawing hooks. For behavior outside those hooks, use the smallest theme-aware change in the existing [pinned GNUstep GUI patch series](../Libraries/gnustep/patches/apply-gui-patches.sh). Keep native target/action, responders and accessibility intact. Test normal `NSButton` and `NSButtonCell` construction and the full [ordinary push-button service reference](#ordinary-push-button-service-reference) in [the native fixtures](../Tests/GNUstep-GUI/). Assert exactly one callback on activation and zero on cancellation or disabled input.
4. **Share one implementation per role.** Native AppKit and the [NativeUI provider](../Libraries/NativeUI/README.md) must use the same Tiger measurements, drawing and input code. The old Aqua provider loads the GNUstep provider as a fallback. Keep the reusable Tiger functions independent of that loader so a GNUstep control cannot call back into itself. Trace which implementation handled each decision. Record any fallback as open.
5. **Wire the preview.** Build both themes through [native-display.sh](../Packaging/Sources/native-display.sh). Stage both in [preview_build.py](../Tests/Lima/preview_build.py) and expose both in [preview_runtime.py](../Tests/Lima/preview_runtime.py). The existing overlay expects one theme. Check [toolkit launches](../Tests/Lima/preview_toolkit_apps.py) and the GNUstep host defaults as well. Keep the selected implementation loaded and update its state. [Loader.c](../Libraries/NativeUI/Loader.c) resolves the provider once per process. Changing an environment variable alone cannot update open controls.

Run these **proposed commands after relocation** from the project root. Preserve the corresponding original task names. Add all affected timing, caption, scaling and service replays before editing their production paths.

```sh
python3 -B Tests/Tiger/tiger-task.py --self-test
python3 -B Tests/Tiger/tiger-task.py ordinary-push-button-intel
python3 -B Tests/Tiger/tiger-task.py ordinary-push-button-reference
python3 -B Tests/Tiger/tiger-task.py ordinary-push-button-layout
python3 -B Tests/Tiger/tiger-task.py ordinary-push-button-hit-geometry
python3 -B Tests/Tiger/tiger-task.py ordinary-push-button-services-reference
python3 -B Tests/Tiger/tiger-task.py shared-appkit-small-button-layout
python3 -B Tests/Tiger/tiger-task.py default-button-intel-timing
python3 -B Tests/Tiger/tiger-task.py shared-caption-scale
python3 -B Tests/Tiger/tiger-task.py stock-controls-coverage
```

## Test the switch in existing windows

The first working native button is an integration checkpoint. Apply the selected appearance through the shared AppKit paths, preserving application state and caller-supplied constraints. Check the same installed applications in both themes before qualifying the remaining toolkit paths.

Open [Workspace’s screenshot panel](../Applications/Workspace/WSScreenshotPanel.m) with the main modifier and Shift+5. Leave it open beside Appearance. Observe **Take Screenshot** and **Record Screen** before the switch, under Tiger, and after restoring NeXTSTEP. The default and ordinary buttons should change in place, retain their app-supplied images and never trigger capture during the switch.

In each state visit [Sharing](../Applications/Preferences/Modules/Sharing/SharingPrefs.m), click **Edit…** and cancel by mouse and keyboard. Check label wrapping, dialog layout and the unchanged service checkboxes. Confirm service state is untouched. This tests both existing objects and newly created dialogs in the same installed applications.

## Restore cumulative toolkit coverage

Qualify push buttons for Milestone 1. Continue in the established Tiger order, one control family at a time. The source inventory lists 44 stock roles across GTK 2, GTK 3, GTK 4 and Qt Widgets. Its historical matrix lists 173 open and three absent combinations. Recompute it after migration. Add GNUstep as an independent native check without dropping any of the four original toolkit paths.

- **Reconcile the bridge first.** Check the old patch series against [NativeUI.h](../Libraries/NativeUI/NativeUI.h), the loader, providers and toolkit consumers. Migrate missing operations such as pointer begin/move/end/cancel incrementally. Preserve existing field offsets and capabilities. Append optional functions with size checks and test old and new callers. Keep Qt-dependent menu and pop-up code in the Qt adapter. An Objective-C desktop still needs Qt application integration.
- **Rebuild the complete dependencies.** Preserve the pinned GTK patches and Qt slider lifetime, dial layout and button activation fixes together. Compare with the compiled input lists. [The Xwayland build](../Applications/Compositor/build-wlroots.py) and GTK2 provider must be qualified together with the compositor, session, window handling, input and accessibility. Verify startup, focus, menus and window handling while retaining the native Wayland path.
- **Work in the documented order.** Finish ordinary and remaining buttons, then selection controls, adjustment controls, indicators, text, views and grouping. Carry earlier controls forward in the full gallery. Replay the original before each change. Check natural constructor size, actual allocation and explicit constraints separately. A forced 22-point field can hide a broken 21-point natural request.
- **Measure behavior and pixels separately.** Compare geometry, captions, glyphs, compositing, clipping, timing, input, accessibility, shortcuts, context menus and editing services as applicable. Verify 100% first, then 125%, 150%, 175%, 200% and a return to 100% with the control open. Record client buffer and output scales. Keep compositor-upscaled results distinct from native rendering.
- **Record coverage precisely.** For each role, state, toolkit and scale, record the local replay identifier, installed entry point, build manifest, observations and open differences. Run the migrated `stock-controls-milestone` check. It should fail while applicable combinations remain open. Scoped improvements can enter the development preview after their own checks pass.

### Verify the whole experience as it grows

Keep the AquaOS sequence for each implementation task. Trace the relevant original paths, run the registered replay before edits, implement the shared behavior, verify at 1×, then check scaling and the cumulative installed gallery. Carry prior results and unresolved differences forward.

Alongside those tests, maintain a desktop workflow inventory from the first preview. Follow real tasks across the shell, application windows and toolkits. For example, open a document, switch applications, return through the Dock, invoke a command, cancel it and resume editing. Compare the sequence against Tiger, including what appears between actions, which window receives input and what state survives. Expand the inventory as integration progresses. Passing every individual control check still leaves these workflows to prove.

## Milestone 1 acceptance checks

Use the [packaged preview](#one-preview-and-one-release) and the same application processes throughout the round trip. Capture the initial NeXTSTEP state before selecting Tiger. Compare equivalent states with the same focus, backdrop, window placement and scale.

- [ ] **Reusable work migrated.** Run all eight original button replays above. Reproduce the relevant AquaOS results with the independently drawn implementation. Verify the package works without the AquaOS checkout, Apple assets or private test inputs.
- [ ] **Real, reversible selection.** Use the mouse and keyboard in Appearance. Verify the effective theme, repeated selection, pane reopening, app launches and recovery from a failed change. Repeat NeXTSTEP → Tiger → NeXTSTEP at least twice. Confirm that the same windows and button instances update in place.
- [ ] **Existing interfaces.** Exercise ordinary and default push buttons in Workspace, Preferences and another installed application. Cover native GNUstep and the existing GTK 2, GTK 3, GTK 4 and Qt Widgets stock paths. Check new dialogs as well as already-open windows. Keep unrelated controls, custom drawing, fonts outside buttons, menus and window frames unchanged.
- [ ] **Tiger appearance.** Test all applicable sizes, default and constrained frames, captions, focus, inactive windows, disabled, hover, pressed and animated states. Compare the complete result, including edges, shadow and surrounding damage. Resolve the inherited focus and disabled-caption differences. The historical 107,514-pixel bezel match alone cannot pass this check.
- [ ] **Tiger interaction.** Verify ordinary first and repeated clicks, hold, drag out and back, outside release, cancellation, keyboard focus, Space, Return, default promotion, programmatic activation and real accessibility Press. Compare timing and callback order with Tiger. Verify held feedback appears before dispatch where required, one callback per accepted action and none for disabled or cancelled input.
- [ ] **Tiger commands and services.** Verify the [original ordinary button service contract](#ordinary-push-button-service-reference) through each applicable installed toolkit API, including full/restricted keyboard focus, key equivalents, accessible role/title/enabled/actions, disabled activation, context-menu absence and app menu precedence, menu dispatch, focus restoration, tooltip lifecycle, value semantics and binding/target/action timing. Preserve app-defined overrides. Trace the shared ownership of each decision and retain every missing or fallback route as open.
- [ ] **NeXTSTEP restoration.** Compare the restored buttons to the original NeXTSTEP captures and event traces. Verify native sizing, caption layout, focus, hit testing, shortcuts, tracking and callbacks, including newly created buttons. Check for stale Tiger pixels, pulse timers, duplicate handlers and layout drift after repeated switching.
- [ ] **Display scales.** Exercise both directions at 100%, 125%, 150%, 175% and 200%, including a scale change with windows open. Verify native rendering, exact 1× comparison, integer-scale area equality, fractional reconstruction and native optical quality using the [procedural verification workflow](#procedural-drawing-and-verification-workflow). Resolve backing and clipping issues. Keep every failed, missing or fallback case visible in the report.

The milestone passes only when all checks hold on the same delivered package. Later shell changes and other control families have separate milestones.

## One preview and one release

Use the existing [MacBook preview workflow](MacBook-Preview.md), [app regression checks](App-Regression-Checks.md) and [project rules](../AGENTS.md). Carry forward the latest verified NEXTSPACE package, including changes delivered by other conversations.

1. **Check preview availability.** Check the actual VM, active workloads and handoff receipts before launching. [Review.command](../Tests/Lima/Review.command) can close a running preview. Respect an active user review and wait for any prior workload to exit and leave a cleanup receipt. Continue offline migration work while the VM is busy.
2. **Verify the build inputs.** Build from a project-local snapshot of the latest accepted sources plus the migration changes. Include required new files and record revisions and hashes in `REVIEW-WORKTREE.json` for local changes. The [commit builder](../Tests/Lima/preview_build.py) uses `git archive` and can omit uncommitted edits. Before promotion, check for newer accepted packages and changed inputs. Rebuild affected components if needed. Preserve unrelated in-progress changes in the checkout.
3. **Stage and verify.** Keep the existing `nextspace-gui` VM, disk and installation. Check storage and project-local write destinations. Verify archive contents, binary and resource hashes, links, active theme, providers and toolkit libraries. Run the registered Tiger normal-widget verifier against the candidate manifest for each changed Aqua role. Preserve its before-and-after hash check. Retain the last accepted package. Verify a bad or incomplete update leaves that package usable.
4. **Exercise the combined installation.** Use the [existing publisher](../Tests/Lima/publish-preview.py), refresh the established archive and SHA-256 sidecar, and launch the exact package through `./Review.command`. Confirm the storage check and visible desktop. Run the Appearance round trip, pane checks, relevant gallery, unmodified applications and ordinary desktop interactions sequentially. Inspect the screen after each action, including repetition, focus, cancellation, selection, scrolling, resizing and zooming where applicable. Keep a failed candidate out of user review and restore the last accepted package if needed.
5. **Leave evidence.** Record the package digest, source hashes, mode, scale, installed paths, captures, actions, failures and teardown receipt. Release ownership after cleanup. If the VM or graphical checks are unavailable, report the unverified scope. Offline results alone cannot establish preview readiness.

## Complete the shell incrementally

After Milestone 1, extend the existing shell as Aqua development progresses. Connect each newly implemented surface to the same Appearance settings.

1. **Reconcile the shell protocol before importing shell patches.** [NEXTSPACE's protocol](../Protocols/nextspace-shell-v1.xml) uses version 28 for application inventory and 29 for Dock window activation. Aqua's `nextspace-window-buttons.patch` extends version 27 with different Apple menu and Dock operations at 28–30. Preserve the current message order and numbers. Append missing requests and events at unused versions, guard them by negotiated support, update [manifest hashes](../Protocols/manifest.json) and rebuild both endpoints. Test an older client and the merged client. Do not pair either side with an incompatible legacy Aqua binary.
2. **Extend the existing Dock.** [WaylandWindowManager.m](../Applications/Workspace/WaylandWindowManager.m) combines window discovery and tile placement in `layoutIcons`. First extract the placement calculation with NeXTSTEP behavior unchanged. Share [settings](../Applications/Workspace/WSDockSettings.m), tile views, pinning, launching, window matching, preview transport and restore actions. Add Aqua's centered layout, magnification calculation, grouping and auto-hide where needed. Test collapse, multi-display placement, overflow, minimize/restore and theme changes with live previews. Preserve user pins and theme-specific placement choices.
3. **Share menu commands and window management.** Extend [native menu handling](../Applications/Workspace/WSNativeMenuConnection.m) with the global presentation alongside detached menus. Verify menu switching, Escape, focus return, shortcuts and single action delivery. Update compositor-drawn frames and toolkit-owned headers at their respective owners. Recalculate work areas and hit regions when toggling.
4. **Retire the old build dependency.** Build and run from NEXTSPACE alone with the sibling project and private references unavailable. Verify that the package contains no Apple assets. Use the local reference harness to evaluate that same package. Account for every source patch, helper, resource, test and open issue. Verify the gallery and real applications in both themes. Keep the sibling project intact. Any later deletion or archival is a separate decision.
5. **Finish Tiger before broadening the selector.** Require original evidence for all inventoried Tiger surfaces and interactions. Then extend the same theme selection to persistent, complete live switching. Verify open GNUstep, GTK and Qt windows retain unsaved text, selection, focus, scroll position and application identity across repeated round trips. Jaguar and Snow Leopard can follow as separately named themes.

## Milestone checklist

- [ ] The staged-file, CI and package checks reject prohibited assets. A clean build runs without any private Tiger inputs.
- [ ] The original Tiger button replays run from NEXTSPACE. Appearance offers one theme selector and handles NeXTSTEP-only installations.
- [ ] [Milestone 1](#milestone-1-acceptance-checks) passes. Selecting Tiger changes push buttons across existing UIs and selecting NeXTSTEP fully restores their original appearance.
- [ ] Each subsequent Aqua control family passes its own checks and the cumulative regressions. Existing NEXTSPACE features keep working.
- [ ] One Dock, menu system, compositor and application set support both themes. The build no longer depends on the AquaOS checkout.
- [ ] The full Tiger experience has separate pixel and behavior comparisons across entire workflows. All mismatches and unverified paths remain open against the 100% target.
- [ ] Complete live switching has its own installed evidence.
