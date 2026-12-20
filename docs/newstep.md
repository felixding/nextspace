# Migrating AquaOS into NEXTSPACE

**Reproduce the complete Mac OS X Tiger Aqua experience in NEXTSPACE, aiming for 100% pixel and behavior fidelity.** Redraw the entire interface ourselves. Never commit Apple assets to this repository.

Keep one checkout, one Objective-C/GNUstep desktop, one Dock and one System Preferences app. NEXTSTEP and Aqua are two modes of the same shell. Continue the AquaOS workflow one control at a time, starting with the ordinary push button. Preferences can ship improvements on NEXTSTEP in parallel.

## Milestone 1 — Tiger push buttons in the existing desktop

**Planned.** In **System Preferences → Appearance**, switch **Shell** from **NEXTSTEP** to **Aqua** and choose **Tiger** under **Theme**. The push buttons in existing windows should immediately look and behave like Tiger. **Switch back to NEXTSTEP and those same buttons must immediately regain their original NEXTSTEP appearance and behavior.** No app relaunch, logout, rebuild or second preview.

| Selection | What the user sees |
| --- | --- |
| NEXTSTEP on initial launch | The current desktop and its original NEXTSTEP push buttons. |
| Aqua with Tiger selected | Tiger push buttons in already-open and newly opened windows. The rest of the interface retains its existing appearance, including the Dock, menus, window frames and other control types. |
| NEXTSTEP again | The original NEXTSTEP buttons in those same windows and in every subsequently opened window. No residual Aqua sizing, shadows, focus rings, animation or input behavior. |

Work in parallel. A migrates the [reusable AquaOS work](#a1-recover-the-actual-aquaos-baseline) and finishes the shared push-button implementation. B adds both [Appearance selectors](#appearance-toggle) and verifies the existing panes. Bring up switching early, then meet the [Milestone 1 acceptance checks](#milestone-1-acceptance-checks) together on one packaged build. The first visible change is an integration checkpoint. Keep the milestone open until the buttons pass in both directions.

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

## Start here

| | Conversation A · Aqua AppKit | Conversation B · System Preferences |
| --- | --- | --- |
| Start today | Inventory AquaOS and reproduce the Intel Tiger button references. | Add the Shell toggle and Theme selector to Appearance, then continue general pane work. |
| Own | Tiger control measurement, drawing, input, accessibility, adapters and their tests. | Pane UI, controllers, navigation, settings, service clients and pane tests. |
| First independent proof | An ordinary GNUstep `NSButton` runs Tiger behavior without any Preferences code. | Test the toggle against fixture replies and a NEXTSTEP-only installation. Check existing font controls. |
| First joint proof | Apply and remove Tiger push-button behavior in live Workspace and application windows. | Switch NEXTSTEP → Aqua with Tiger → NEXTSTEP. Verify restoration against the original windows and exercise existing panes. |

Use the [toggle contract](#appearance-toggle) below so both conversations can proceed independently. Leave major Dock, menu and file manager changes for later.

| Work order | Follow these sections |
| --- | --- |
| A | [Recover the baseline](#a1-recover-the-actual-aquaos-baseline) → [first native button](#a2-bring-up-one-real-aqua-button) → [toolkit coverage](#a3-restore-cumulative-toolkit-coverage) |
| B | [Appearance](#appearance-toggle) → [general Preferences and the joint test](#b-keep-preferences-moving-independently) |
| Both | [Checkout rules](#how-to-work-in-one-checkout) → [packaged preview](#one-preview-and-one-release) → [remaining shell work](#complete-the-shell-incrementally) |

### Prompts for the two conversations

Use the existing NEXTSPACE folder and current branch for both.

**A · Aqua AppKit**

> Read AGENTS.md and docs/newstep.md. Own Milestone 1's AquaOS migration, shared AppKit push buttons and Workspace handling of shell and theme. Continue AquaOS's original replay, implementation and installed verification workflow. Redraw the buttons ourselves, reuse the reviewed code and tests, and keep Apple assets out of Git and the build. Finish Tiger push buttons in real UIs and prove live restoration of NEXTSTEP buttons with B. Preserve outstanding differences and regression evidence. Leave Preferences to B. Follow the shared-file and preview rules.

**B · System Preferences**

> Read AGENTS.md, docs/newstep.md and docs/System-Preferences-Pane-Development.md. Own System Preferences. Implement the Appearance shell toggle and Tiger theme selector using the agreed session request. Preserve fonts and search. Continue general pane work using ordinary GNUstep controls while A migrates Aqua. Leave the Workspace handler and control implementation to A. Test independently on NEXTSTEP, then verify Milestone 1's live round trip together on existing UIs. Follow the same artwork, shared-file and preview rules.

## How to work in one checkout

| Area | Writer |
| --- | --- |
| `Libraries/gnustep/aqua-theme/`, `Libraries/NativeUI/Aqua/`, `Tests/Tiger/`, `docs/tiger/` (new) | A |
| `Libraries/NativeUI/`, `Libraries/ForeignScrollers/`, GNUstep GUI patches and control fixtures | A for control work. Keep changes narrow and test both modes. |
| [Preferences](../Applications/Preferences/), including its makefiles, pane resources and helpers | B |
| [Pane tests](../Tests/Wayland/preferences.py), [pane transition probe](../Tests/GNUstep-GUI/PaneTransitionProbe.m), pane-specific service tests and [pane guide](System-Preferences-Pane-Development.md) | B |
| Workspace handler for `shell-mode`, mode selection at launch, mode-change notification, asset checks and preview packaging | A. B calls the existing settings client without changing its transport. |
| Shared framework APIs, Workspace, compositor, protocols, packaging, preview scripts and shared test drivers | One writer per change. A owns migration wiring. B owns agreed settings changes. Coordinate before touching the same file. |

1. **Check before editing.** Read the current status, staged and unstaged diffs for target files, and untracked files. Both projects had work in progress when this plan was written. Preserve it, even inside an assigned directory. Use one branch and the existing checkout. Avoid resets, stashes, bulk staging, whole-tree formatting and generated-file churn. Git commits, new branches and pushes each need their own authorization.
2. **Keep coordination local.** Use two short, ignored notes under `.build/newstep/`, `aqua.md` and `preferences.md`. Each conversation writes its own note. Record active scope, shared paths claimed, requested API changes, last verified build and outstanding failures. Read both before touching shared files or using the VM. No shared progress document to merge.
3. **Resolve overlaps by ownership.** If B needs a missing control behavior, leave A the ordinary constructor, input sequence, expected result and failing capture. If A finds a fixed pane frame clipping a correctly measured button, B owns that layout fix. Keep working on unrelated files. For a shared API, agree on the smallest compatible addition, assign one writer and let the other consume it after its tests pass.
4. **Isolate outputs.** Keep scratch builds and logs in separate ignored directories inside NEXTSPACE. Use short paths where socket lengths matter. A single writer owns a shared build directory or published package at a time. A passing build must identify the inputs it actually compiled.
5. **Serialize integration.** Use the [preview rules below](#one-preview-and-one-release) even for a quick graphical check. A conversation waiting for the VM can work on source and offline tests.

## Appearance toggle

Use the existing **Appearance** entry. [PrefsController.m](../Applications/Preferences/PrefsController.m) already maps it to the [Font module](../Applications/Preferences/Modules/Font/Font.m). B adds two settings above the existing font options.

| Setting | Behavior |
| --- | --- |
| **Shell** | A two-segment toggle with **NEXTSTEP** and **Aqua**. Selecting NEXTSTEP restores the existing settings and disables the Aqua theme selector. |
| **Theme** | A pop-up with **Tiger** as the first and only Aqua theme for this milestone. Selecting Aqua preselects Tiger and applies both together. Choosing Tiger again is harmless. Display the active choice and never show Tiger as active under NEXTSTEP. |

Keep the icon, font panel, sample text, antialiasing settings and saved values. Add search terms for shell, theme, desktop appearance, NEXTSTEP, Aqua and Tiger. Expose both settings, their selections and disabled states to keyboard and accessibility users.

### Shared contract for the first change

Reuse [OSERequestSessionSettings](../Frameworks/SystemKit/OSESessionSettings.h) and Workspace's [nextspaceSettingsRequest:](../Applications/Workspace/WaylandWindowManager.m), as the [Desktop pane](../Applications/Preferences/Modules/Screen/DesktopPrefs.m) does. Proposed dictionaries are shown in JSON for readability. The existing client supplies the schema.

| Operation | Dictionary |
| --- | --- |
| Read current mode | `{"action":"shell-mode"}` |
| Select Aqua and Tiger together | `{"action":"shell-mode","mode":"aqua","theme":"tiger"}` |
| Return to NEXTSTEP | `{"action":"shell-mode","mode":"nextstep"}` |
| Effective Aqua selection | `{"mode":"aqua","theme":"tiger","available":["nextstep","aqua"]}` |
| Effective NEXTSTEP selection | `{"mode":"nextstep","available":["nextstep","aqua"]}` |
| Unavailable or failed change | Return the retained selection and available choices with an error, e.g. `{"mode":"nextstep","available":["nextstep"],"error":"…"}` |

- **A owns the session state.** Workspace accepts only the two combinations above. Validate and apply the pair in one operation, clearing the active Aqua theme on return to NEXTSTEP. Read requests and repeated selections have no side effects. On failure, retain the previous selection and resources. On a successful change, post one session-scoped `NXTShellModeDidChange` notification after completing the request. Observers re-read state on the next event-loop turn to avoid a nested call into Workspace.
- **Use the same choice everywhere.** Keep the preview selection for this session, including Preferences relaunches. Start a fresh session on NEXTSTEP during early development. Apply it locally in Workspace and pass it to new clients before control creation. Reuse the session settings path for clients that start independently. Keep GNUstep and the desktop toolkit bridge in sync without making the GUI library depend on Preferences.
- **B owns both selectors.** Read on entry and after a change notification. Reflect the reply, disable Aqua when unavailable and explain why. An older Workspace may return no reply. Disable switching in that case, keep fonts usable and retry on reopening. After a timeout re-read the effective pair. Never indicate success from a click alone. Leave global font defaults untouched.
- **Refresh the live interface.** Enable Aqua once the packaged Tiger push-button implementation is available. In each running client invalidate old measurements, cached artwork, timers, hit regions and focus damage. Lay out and redraw the affected views together. Switching back must resume the original NEXTSTEP drawing and input paths. Keep non-button roles on their existing paths. Show “Tiger preview currently changes push buttons only.” during Milestone 1.
- **Protect open work.** Complete or cancel any active tracking safely before changing the button implementation. Preserve windows, documents, unsaved edits, selection, keyboard focus and scroll position. A change of appearance must never fire an application action. Reopening a window or relaunching an app to see the new buttons counts as a failed live switch.

**B can test immediately** with fixture replies for both selections, missing Tiger resources, invalid pairs, an old service, failure, repeated clicks and a delayed reply. Use the real session for acceptance.

## What belongs where

**NEXTSPACE** is the project and installed system. **NEXTSTEP** and **Aqua** are shell modes. A **theme** is the part that supplies visual resources and GNUstep drawing hooks. The shell also controls menu placement, Dock behavior, window policy and shortcuts. AppKit owns control behavior in applications.

| Shared once | Varies by mode |
| --- | --- |
| GNUstep AppKit classes, app-facing APIs, models, delegates and target/action | Metrics, painting, text layout, tracking, focus, animation and command behavior where the original differs |
| One Preferences host, pane controllers, service operations and settings storage | Control metrics and any genuinely different view composition |
| App identities, window inventory, launching, activation, minimize/restore and preview transport | Dock layout, grouping rules, magnification, collapse and hiding |
| App menu commands, shortcuts and dispatch | Detached menus or global bar, focus return and navigation |
| wlroots compositor, session, outputs, clipboard and input infrastructure | Frame artwork, window buttons, work areas and applicable window interactions |

Use `nextstep` and `aqua` for mode identifiers. Tiger is the first Aqua target. Name mode-specific shell code `nextstep-shell` and `aqua-shell` where a split is needed. Keep shared code in Workspace. There is one shell process.

Use `nextstep-theme` and `aqua-theme` for the theme sources. The existing [nextspace-theme](../Libraries/gnustep/nextspace-theme/) builds `NextSpace.theme`. Rename its source directory in a separate mechanical change with build, artwork and test references updated together. Preserve the installed bundle name and existing defaults through a compatibility mapping. Keep public NEXTSPACE paths, protocol names and VM identity stable.

## A1. Recover the actual AquaOS baseline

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
| `desktop/appkit_provider.c`, other AppKit sources and relevant `src/` headers | `Libraries/NativeUI/Aqua/`. Reuse our own C calculations, state handling and integration code after review. Replace dependencies on original resources with our own drawing. Keep translated reference routines in the local test setup. |
| `desktop/nextspace-*.patch` | Compare each change with current NEXTSPACE. Integrate the still-needed changes into their owning sources, with a test. Record superseded and deferred hunks. |
| Pinned GTK and Qt patches | Retain required toolkit patches in the package build with source hashes, ordering and regression checks. Keep support for unmodified Linux applications. |
| Qt desktop, Dock, menus, dialogs and `aquaos-session` | Use as behavioral references. Port missing behavior to existing Objective-C components. Keep the NEXTSPACE session and launcher. |

**Start with the ordinary push-button action repair.** Its local `.aqua-tab-input/ordinary-push-button-services/activation-repair/` contains `compiled-source-inputs.list`, source archives, receipts and a published manifest. The recorded manifest SHA-256 is `bc4016a0b943f1717079dec2ae657714b939a2fbdf2f524f4c695b151a9f257a`. Verify the artifacts and check for a newer accepted release. This receipt covers semantic activation. Focus compositing, disabled captions and some scaled backing paths remained open.

For Milestone 1, inventory each reusable component with its source hash, intended destination, dependencies and verification case. Bring over the reviewed measurement and input logic, adapter changes, original replay tools and regression tests needed by push buttons first. Inspect `desktop/appkit_button_scale.inc` carefully. Its geometry is useful, but its color calculations sample the original artwork. Reimplement that shading with our own drawing code. Track superseded and deferred work separately so later roles can reuse it without importing the old Qt desktop.

**Exit when** the local reference harness can locate the first button's required inputs by hash and run the original replays inside NEXTSPACE. Verify the product build has no dependency on those inputs. List dependencies still missing for later roles. Keep the old project intact through the entire migration.

## A2. Bring up one real Aqua button

1. **Reproduce before porting.** Confirm the Intel Tiger 10.4.5 build `8H1619`. Relocate the registered verifier and its imports, including the previously ignored replay helpers. Retain the read-only sandbox, task prerequisites, failure exit codes and checks against stale evidence. Update the role-table parser and paths together. Reject a missing original, a mismatched manifest and a substituted toolkit default in negative tests.
2. **Redraw and compare.** Implement the button from the measured geometry, shading and state transitions using our own drawing code. Compare the result at 1× against the local reference. Trace natural size, title placement, bezel, hit geometry, held frame, release and callback sequence. Replace Qt-specific first-party presentation and event plumbing with Objective-C. Use this same method throughout the desktop.
3. **Connect an ordinary GNUstep control.** Use a sibling `GSTheme` bundle for drawing hooks. For behavior outside those hooks, use the smallest mode-aware change in the existing [pinned GNUstep GUI patch series](../Libraries/gnustep/patches/apply-gui-patches.sh). Keep native target/action, responders and accessibility intact. Test through a normal `NSButton` and `NSButtonCell` in [the native fixtures](../Tests/GNUstep-GUI/). Include mouse, drag out/back, cancel, Space, default Return, programmatic click, accessibility Press, disabled and inactive states. Assert exactly one callback on activation and zero on cancellation or disabled input.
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

**Integration checkpoint.** Once a native button changes in place and back, run the joint test with B. Continue through A3 for push buttons and close all [Milestone 1 acceptance checks](#milestone-1-acceptance-checks) before moving to another control family.

## B. Keep Preferences moving independently

1. Implement [Shell and Theme in Appearance](#appearance-toggle) using standard AppKit controls. Preserve the existing `Font.preferences` bundle identity and load its view on demand. Register search terms without instantiating the pane. Verify tab order, keyboard activation, search reveal, window sizing, Back and Show All.
2. Continue one [PrefsModule](../Applications/Preferences/Preferences.h) per feature, following the [pane development guide](System-Preferences-Pane-Development.md). Keep one settings model and one path for validation, apply, cancel, error and readback. Workspace still owns wallpaper rotation, the compositor owns display transactions and the existing Sharing helper owns service operations.
3. Let AppKit measure labels, controls and focus margins. Recompute layout on a metric change using the current model. Preserve pending edits, selection and scroll positions. Keep app-specific groupings in the pane. Avoid shell-name branches, Tiger pixel corrections and duplicate pane bundles. If an original requires a different arrangement, change only that view composition.
4. Test ordinary first clicks, repeated activation, focus traversal, keyboard shortcuts, cancellation, failed writes, readback and reopening. Retain existing NEXTSTEP checks while Aqua is incomplete. Add shared semantic assertions and separate visual expectations where the two modes intentionally differ.

**First joint test.** Open [Workspace’s screenshot panel](../Applications/Workspace/WSScreenshotPanel.m) with the main modifier and Shift+5. Leave it open beside Appearance. Observe **Take Screenshot** and **Record Screen** before the switch, under Aqua with Tiger, and after restoring NEXTSTEP. The default and ordinary buttons should change in place, retain their app-supplied images and never trigger capture during the switch.

In each state visit [Sharing](../Applications/Preferences/Modules/Sharing/SharingPrefs.m), click **Edit…** and cancel by mouse and keyboard. Check label wrapping, dialog layout and the unchanged service checkboxes. Confirm service state is untouched. This tests both existing objects and newly created dialogs in the same installed applications.

## A3. Restore cumulative toolkit coverage

The first native preview unblocks the joint test. Continue the Tiger role order in parallel with B. Keep one active control family in A. The source inventory lists 44 stock roles across GTK 2, GTK 3, GTK 4 and Qt Widgets. Its historical matrix lists 173 open and three absent combinations. Recompute it after migration. Add GNUstep as an independent native check without dropping any of the four original toolkit paths.

- **Reconcile the bridge first.** Check the old patch series against [NativeUI.h](../Libraries/NativeUI/NativeUI.h), the loader, providers and toolkit consumers. Migrate missing operations such as pointer begin/move/end/cancel incrementally. Preserve existing field offsets and capabilities. Append optional functions with size checks and test old and new callers. Keep Qt-dependent menu and pop-up code in the Qt adapter. An Objective-C desktop still needs Qt application integration.
- **Rebuild the complete dependencies.** Preserve the pinned GTK patches and Qt slider lifetime, dial layout and button activation fixes together. Compare with the compiled input lists. [NEXTSPACE currently disables Xwayland](../Applications/Compositor/build-wlroots.py). Bring over Aqua's GTK 2 support as a coordinated compositor and packaging change. Verify startup, focus, menus and window handling before counting GTK 2. Keep the native Wayland path working.
- **Work in the documented order.** Finish ordinary and remaining buttons, then selection controls, adjustment controls, indicators, text, views and grouping. Carry earlier controls forward in the full gallery. Replay the original before each change. Check natural constructor size, actual allocation and explicit constraints separately. A forced 22-point field can hide a broken 21-point natural request.
- **Measure behavior and pixels separately.** Compare geometry, captions, glyphs, compositing, clipping, timing, input, accessibility, shortcuts, context menus and editing services as applicable. Verify 100% first, then 125%, 150%, 175%, 200% and a return to 100% with the control open. Record client buffer and output scales. Keep compositor-upscaled results distinct from native rendering.
- **Record coverage precisely.** For each role, state, toolkit and scale, record the local replay identifier, installed entry point, build manifest, observations and open differences. Run the migrated `stock-controls-milestone` check. It should fail while applicable combinations remain open. Scoped improvements can enter the development preview after their own checks pass.

### Verify the whole experience as it grows

Keep the AquaOS sequence for each implementation task. Trace the relevant original paths, run the registered replay before edits, implement the shared behavior, verify at 1×, then check scaling and the cumulative installed gallery. Carry prior results and unresolved differences forward.

Alongside those tests, maintain a desktop workflow inventory from the first preview. Follow real tasks across the shell, application windows and toolkits. For example, open a document, switch applications, return through the Dock, invoke a command, cancel it and resume editing. Compare the sequence against Tiger, including what appears between actions, which window receives input and what state survives. Expand the inventory as integration progresses. Passing every individual control check still leaves these workflows to prove.

## Milestone 1 acceptance checks

Use the [packaged preview](#one-preview-and-one-release) and the same application processes throughout the round trip. Capture the initial NEXTSTEP state before activating Aqua. Compare equivalent states with the same focus, backdrop, window placement and scale.

- [ ] **Reusable work migrated.** Run all eight original button replays above. Reproduce the relevant AquaOS results with the independently drawn implementation. Verify the package works without the AquaOS checkout, Apple assets or private test inputs.
- [ ] **Real, reversible selection.** Use the mouse and keyboard in Appearance. Verify the effective shell and theme, repeated selection, pane reopening, app launches and recovery from a failed change. Repeat NEXTSTEP → Aqua with Tiger → NEXTSTEP at least twice. Confirm that the same windows and button instances update in place.
- [ ] **Existing interfaces.** Exercise ordinary and default push buttons in Workspace, Preferences and another installed application. Cover native GNUstep and the existing GTK 2, GTK 3, GTK 4 and Qt Widgets stock paths. Check new dialogs as well as already-open windows. Keep unrelated controls, custom drawing, fonts outside buttons, menus and window frames unchanged.
- [ ] **Tiger appearance.** Test all applicable sizes, default and constrained frames, captions, focus, inactive windows, disabled, hover, pressed and animated states. Compare the complete result, including edges, shadow and surrounding damage. Resolve the inherited focus and disabled-caption differences. The historical 107,514-pixel bezel match alone cannot pass this check.
- [ ] **Tiger interaction.** Verify ordinary first and repeated clicks, hold, drag out and back, outside release, cancellation, keyboard focus, Space, Return, default promotion, programmatic activation and real accessibility Press. Compare timing and callback order with Tiger. Verify held feedback appears before dispatch where required, one callback per accepted action and none for disabled or cancelled input.
- [ ] **NEXTSTEP restoration.** Compare the restored buttons to the original NEXTSTEP captures and event traces. Verify native sizing, caption layout, focus, hit testing, shortcuts, tracking and callbacks, including newly created buttons. Check for stale Tiger pixels, pulse timers, duplicate handlers and layout drift after repeated switching.
- [ ] **Display scales.** Exercise both directions at 100%, 125%, 150%, 175% and 200%, including a scale change with windows open. Resolve backing and clipping issues. Keep every failed, missing or fallback case visible in the report.

The milestone passes only when all checks hold on the same delivered package. Later shell changes and other control families have separate milestones.

## One preview and one release

Use the existing [MacBook preview workflow](MacBook-Preview.md), [app regression checks](App-Regression-Checks.md) and [project rules](../AGENTS.md). This applies from the first pane change. A owns the first combined build. Either conversation can subsequently test a scoped change when it has exclusive use of the preview.

1. **Take one turn.** Check both notes, the actual VM and active user review before running the launcher. [Review.command](../Tests/Lima/Review.command) can close a running preview. Reserve the whole build, install, test and cleanup interval with one shared, atomically acquired lock under `.build/newstep/`. Record the owner and task. A build-only lock does not cover the GUI. Wait for the prior process and its cleanup receipt. Respect an ongoing user review.
2. **Freeze the inputs.** Build from a project-local source snapshot with the last accepted changes from both conversations and the intended candidate. Include required new files. Record revisions and hashes, including `REVIEW-WORKTREE.json` for local changes. Recheck hashes before promotion. The [commit builder](../Tests/Lima/preview_build.py) uses `git archive` and can omit uncommitted edits. Verify the development snapshot path during migration and add the missing input handling if necessary. Never publish a candidate that drops the other conversation's accepted work.
3. **Stage and verify.** Keep the existing `nextspace-gui` VM, disk and installation. Check storage and project-local write destinations. Verify archive contents, binary and resource hashes, links, active theme, providers and toolkit libraries. Run the registered Tiger normal-widget verifier against the candidate manifest for each changed Aqua role. Preserve its before-and-after hash check. Retain the last accepted package. Verify a bad or incomplete update leaves that package usable.
4. **Exercise the combined installation.** Use the [existing publisher](../Tests/Lima/publish-preview.py), refresh the established archive and SHA-256 sidecar, and launch the exact package through `./Review.command`. Confirm the storage check and visible desktop. Run the Appearance round trip, pane checks, relevant gallery, unmodified applications and ordinary desktop interactions sequentially. Inspect the screen after each action, including repetition, focus, cancellation, selection, scrolling, resizing and zooming where applicable. Keep a failed candidate out of user review and restore the last accepted package if needed.
5. **Leave evidence.** Record the package digest, both source inputs, mode, scale, installed paths, captures, actions, failures and teardown receipt. Release ownership after cleanup. If the VM or graphical checks are unavailable, report the unverified scope. Offline results alone cannot establish preview readiness.

## Complete the shell incrementally

After Milestone 1, schedule these as separate changes with one writer each. Continue pane work and Tiger control qualification independently. Make each newly implemented surface participate in the same Appearance settings.

1. **Reconcile the shell protocol before importing shell patches.** [NEXTSPACE's protocol](../Protocols/nextspace-shell-v1.xml) uses version 28 for application inventory and 29 for Dock window activation. Aqua's `nextspace-window-buttons.patch` extends version 27 with different Apple menu and Dock operations at 28–30. Preserve the current message order and numbers. Append missing requests and events at unused versions, guard them by negotiated support, update [manifest hashes](../Protocols/manifest.json) and rebuild both endpoints. Test an older client and the merged client. Do not pair either side with an incompatible legacy Aqua binary.
2. **Extend the existing Dock.** [WaylandWindowManager.m](../Applications/Workspace/WaylandWindowManager.m) combines window discovery and tile placement in `layoutIcons`. First extract the placement calculation with NEXTSTEP behavior unchanged. Share [settings](../Applications/Workspace/WSDockSettings.m), tile views, pinning, launching, window matching, preview transport and restore actions. Add Aqua's centered layout, magnification calculation, grouping and auto-hide where needed. Test collapse, multi-display placement, overflow, minimize/restore and mode changes with live previews. Preserve user pins and mode-specific placement choices.
3. **Share menu commands and window management.** Extend [native menu handling](../Applications/Workspace/WSNativeMenuConnection.m) with the global presentation alongside detached menus. Verify menu switching, Escape, focus return, shortcuts and single action delivery. Update compositor-drawn frames and toolkit-owned headers at their respective owners. Recalculate work areas and hit regions when toggling.
4. **Retire the old build dependency.** Build and run from NEXTSPACE alone with the sibling project and private references unavailable. Verify that the package contains no Apple assets. Use the local reference harness to evaluate that same package. Account for every source patch, helper, resource, test and open issue. Verify the gallery and real applications in both modes. Keep the sibling project intact. Any later deletion or archival is a separate decision.
5. **Finish Tiger before broadening the selector.** Require original evidence for all inventoried Tiger surfaces and interactions. Then extend the same toggle to persistent, complete live switching. Verify open GNUstep, GTK and Qt windows retain unsaved text, selection, focus, scroll position and application identity across repeated round trips. Jaguar and Snow Leopard can follow as Aqua variants.

## Milestone checklist

- [ ] The staged-file, CI and package checks reject prohibited assets. A clean build runs without any private Tiger inputs.
- [ ] A reproduces the original button replays from NEXTSPACE. B independently delivers the Appearance UI and NEXTSTEP-only tests.
- [ ] [Milestone 1](#milestone-1-acceptance-checks) passes. Aqua with Tiger changes push buttons across existing UIs and switching back fully restores NEXTSTEP.
- [ ] A continues one control family at a time. B continues general panes. Each verified package carries both sets of accepted changes.
- [ ] One Dock, menu system, compositor and application set support both modes. The build no longer depends on the AquaOS checkout.
- [ ] The full Tiger experience has separate pixel and behavior comparisons across entire workflows. All mismatches and unverified paths remain open against the 100% target.
- [ ] Complete live switching has its own installed evidence.
