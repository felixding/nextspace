# Tiger ordinary push buttons

## Original reference

- AquaOS source revision `e69b3821fee32c927bec191f3c5f26a10ad57944`, recovered from the sibling read-only checkout.
- Intel Tiger 10.4.5 build `8H1619`. The local reference-input manifest holds the source paths, checksums and byte counts. It pins the accepted activation-repair release manifest `bc4016a0b943f1717079dec2ae657714b939a2fbdf2f524f4c695b151a9f257a` and compiled-input archive.
- The current AquaOS working copy had additional button, field and search work. The reference's historical `appkit-input-check.py` had one pulse-check block and the current source had two. Both are retained privately, and the original verifier uses the revision-pinned historical input.
- Reference tools and selected test scripts live in `Tests/Tiger/Tools`. The reference copy is private in `.build/tiger/reference`. `python3 -B Tests/Tiger/Tools/recover-reference.py --source ../aquaos` verifies or reconstitutes the pinned input snapshot. With the snapshot prepared, the launcher denies reads from the sibling and writes outside its local replay scratch.

| Registered replay | Reproduced original result |
| --- | --- |
| `ordinary-push-button-intel` | 35 native 1× comparisons |
| `ordinary-push-button-reference` | Translated AppKit worker, TextEdit callers, button crops and retained timing frames |
| `ordinary-push-button-layout` | 200 regular and small AppKit layout replays |
| `ordinary-push-button-hit-geometry` | 1,720 initial and tracking boundaries across 128 allocations |
| `ordinary-push-button-services-reference` | AX Press, programmatic activation and original callback order |
| `shared-appkit-small-button-layout` | 9 layouts, 35 Quartz placements and 268,863 destination pixels |
| `default-button-intel-timing` | 386 retained original frames and four held-key actions |
| `shared-caption-scale` | 1,442 existing and 824 additional mask replays across five scales |

These results qualify the original reference harness. They are independent of the new drawing implementation. The original archived toolkit sources and captures remain private and may be used only for comparison.

## Implementation and qualification

The native patch routes ordinary GNUstep button drawing, size, hit geometry and activation through a separate `Tiger.theme` object while retaining the current GNUstep theme for other hooks. Workspace controls the session selection through `OSERequestSessionSettings`. The Appearance pane exposes the effective selection and uses the session change notification.

The original AquaOS toolkit provider and GTK/Qt activation patches used the translated Apple code and artwork. The new face derives its geometry from observed dimensions and uses independently authored gradients. The GTK 3, GTK 4 and Qt adapters use the shared native drawing and natural size when Tiger is selected and refresh when the selection changes. Their original widget classes still own action delivery.

## Source reconciliation

The accepted AquaOS compiled source list and source archive are pinned in [reference-inputs.json](reference-inputs.json). The current desktop source files referenced below have additional private hash entries in that manifest. The old artwork headers and translated original AppKit routines remain in the private reference archive.

| AquaOS source | NEXTSPACE disposition |
| --- | --- |
| `appkit_provider.c`, `appkit_button_scale.inc` | Independent face and shared geometry in `NXTTigerTheme.m` and `TigerPushButton.c`; previous color sampling is reference-only. |
| `nextspace-button-events.patch` | Existing NativeUI ABI retained with an optional appearance query and control window activation flag. Full pointer and action repair remains open. |
| `nextspace-stock-button-action.patch`, `gtk2-stock-button-action.patch`, `gtk3-stock-button-action.patch`, `qt6-stock-button-action.patch` | Historical activation boundaries recorded; native AppKit implements the timed `performClick` path. Toolkit accessibility dispatch and synchronous callback ordering remain open. |
| `qt6-slider-action-lifetime.patch`, `qt6-stock-dial-layout.patch` | Required predecessors if rebuilding the stock Qt Widgets library. The current NEXTSPACE adapter build uses the distribution Qt library. |
| `gtk2_theme.c`, `nextspace-xwayland.patch` | Private source retained. GTK 2 requires a coordinated Xwayland compositor and packaging migration; that route is open. |

## Initial installed evidence

The second package (`2635ae075b92a4d976f03e6176cfcdd4a8cdb5b571a0841d31a2d5072e29eea5`) passed the established 100% preview launcher and storage check. The existing Workspace screenshot toolbar and Preferences Sharing dialog changed in place. The screenshot toolbar retained both captions and images, and the Record Screen button was pixel-identical after returning to NEXTSTEP. Sharing's newly opened Cancel and OK buttons used the Aqua brush; cancelling left the service state unchanged. Invalid shell/theme requests and repeated selection retained the effective pair. The default face, automatic Return image and shell selector keyboard interaction needed further fixes after that review. The GUI session `macbook-preview-h6m7wrne` was stopped and its cleanup receipt showed no live processes or errors.

Use `Tests/Tiger/compare-push-button.py` to compare an installed 1× capture with the original replay. Pass the observed cell origin, role, matching state and exact package digest. It uses the captured adjacent backing rows and counts every differing pixel in the cell and its three-pixel surroundings. It returns a nonzero result for any mismatch. As a negative check, a retained original regular Cancel crop with its known two-level compositing residual was rejected (372 of 4,080 pixels differed, maximum channel error 2).

The third cumulative package (`62f700f11d53729ace81602ec1b8bc8c42a7323eea182eefa3516a57c86a6368`) preserved the verified Bluetooth installation. Its 100% session `macbook-preview-txvxza0q` passed the storage gate and opened the normal desktop. The direct left and right keyboard selections worked in Appearance, and the restored Record Screen region had zero differing pixels. The Sharing dialog showed the blue pulsing default without the automatic Return image and cancelled with Escape after the screenshot toolbar was closed. The service selection was unchanged.

The native stock fixture retained button identities and unsaved text through the mode switch. The natural Cancel request changed from 57×20 to 68×32 and returned to 57×20. Inside release and Return each produced one action. Disabled and outside-release trials produced none. The held appearance persisted after an accepted release, which requires an explicit redraw fix. The matched regular Cancel comparison on the independently drawn face differed at 2,167 of 4,080 pixels (maximum channel error 231). The capture and original replay result are in `.build/tiger/build/native-regular-cancel-comparison.log`.

GTK 3 and GTK 4 loaded their respective adapters, drew the original faces on launch, delivered a single stock click each, and failed to update live. Qt 6 opened with the correct initial Aqua selection but did not restore its existing faces when NEXTSTEP was selected. The preview and each fixture were closed before the next workload. The preview cleanup receipt reported no live or detached processes, no errors and a removed socket directory.

The fourth package (`c6a8194d639dbb8f8cacc0cdaf411865e9d75fff6d18298ace205314d7d80eca`) corrected the foreign event-loop pump. GTK 3 now changed and restored its existing faces twice, showed held feedback and delivered two accepted clicks with no callback from the disabled button. GTK 4 switched and restored but allocated excessively small Aqua buttons. Qt Widgets switched ordinary buttons live but retained cached faces on the reverse trip. The native probe missed an appearance notification on both attempts in this session. These gaps led to a session-local generation marker for missed notifications, explicit backing invalidation when the face changes, and GTK 4 child measurement invalidation. Workspace's service remains the source of the selected pair. Session `macbook-preview-58sayitl` closed with no remaining processes or errors.

The fifth package (`7a00cddbc9cd450fc81ea3fa3b0da438973b5b95f94e128cf0c10113391f6841`) restored the reliable native live switch and fixed the held release. The running native Probe retained five button identities, two accepted actions and its unsaved text through both selections at 100%, 125%, 150%, 175%, 200% and back to 100%. It used client buffer sizes of 342×214, 428×268, 513×321, 599×375 and 684×428 respectively. Across the five matched before/restored button regions, all 300,560 pixels matched. During an accepted Cancel track the default temporarily became clear, and release removed the held face and resumed the blue default. Disabled and outside release delivered no additional action.

GTK 3, GTK 4 and Qt 6 all switched ordinary faces in place and restored the original rectangular faces at 100%. Each stock fixture received exactly one Save via Return and one Cancel via pointer, preserving its text. GTK 4 had adequate natural height after the child resize fix. Active default color and some press feedback in GTK 4 and Qt still needed explicit model invalidation. The toolkit windows expanded to accommodate Aqua layouts and may retain the expanded window width on returning to NEXTSTEP. Session `macbook-preview-49v7l6nm` closed with no remaining processes or errors. The native five-scale captures and exact before/restored counts remain in `.build/tiger/build/fifth-native-density` and `fifth-native-density.jsonl`.

The sixth package (`e9cb09989982b9105d0ae58ce442a70b259a69410daa6be0f8b91791f3cc7b73`) passed the active/default and held-state correction in GTK 4 and Qt 6. GTK 4 and Qt 6 preserved the same window process and unsaved text through five densities and returned to their original button pixels in matched states. All three toolkits logged exactly one Save and one Cancel, with no switch action. GTK 3 also round-tripped at every density, but its 125%, 150% and 175% button strips retained 332, 2 and 243 differing pixels respectively, and the default did not repaint blue reliably after the scale changes. Qt emitted a stale device pixel ratio diagnostic during a scale transition; the repeated matched-focus 125% capture had zero button differences. The sixth native comparison retained the exact original mismatch count of 2,167/4,080. The actual 200% desktop capture is `.build/tiger/build/sixth-review-aqua-200.png`. Preview `macbook-preview-85fbs5oe` closed cleanly.

## Current development preview

The seventh cumulative package (`3514acaf6bafcec7d784fd22be64724c5d11408251ce3c8d3a1393523a77ffc1`) preserves the Bluetooth release. Its normal `Review.command` launch passed the storage check with 2,871 MiB available. Each native or foreign fixture ran in sequence in session `macbook-preview-tizts_ds`. The running window and unsaved text survived the live mode and density changes. Return and pointer Cancel delivered two accepted actions per fixture, with no additional action caused by a switch.

| Restored NEXTSTEP button regions | 100% | 125% | 150% | 175% | 200% |
| --- | ---: | ---: | ---: | ---: | ---: |
| GNUstep | 0 / 25,280 | 0 / 39,200 | 0 / 57,120 | 0 / 77,840 | 0 / 101,120 |
| GTK 3 | 0 / 9,324 | 391 / 14,456 | 41 / 21,248 | 384 / 28,712 | 0 / 37,296 |
| GTK 4 | 0 / 9,828 | 0 / 15,236 | 0 / 22,464 | 0 / 30,266 | 0 / 39,312 |
| Qt 6 | 0 / 11,214 | 0 / 17,368 | 0 / 25,600 | 0 / 34,558 | 0 / 44,856 |

Each cell counts differing pixels over the sampled region after switching back, with matching focus and backing. GTK 3 now shows its blue default at each tested density. Its fractional-scale edge differences remain open. Qt emits a stale device-pixel-ratio diagnostic during the scale transition. The foreign window layout can retain an expanded width following restoration.

The real Workspace screenshot toolbar changed and restored its buttons in place, including the supplied icons. Sharing's Local Hostname dialog opened repeatedly, with a blue default and a white Cancel button. Mouse Cancel and Escape both closed it, leaving the hostname and service settings intact. In Appearance, the archived Set Font button still uses the rectangular style. The custom Show All toolbar cell also retains its rectangular appearance.

The exact package's independently drawn regular Cancel remained different from original Tiger in 2,167 of 4,080 pixels at 1× (maximum channel error 231). The strict comparison returned failure. Its output is `.build/tiger/build/final-native-original-comparison.log`.

Actual desktop captures at 200% are `.build/tiger/build/final-review-aqua-200.png` and `.build/tiger/build/final-review-nextstep-200.png`. The final stock fixture density contact sheets and native action log are in the same local build directory. After the ordinary Sharing interaction, Appearance was returned to NEXTSTEP and the output to 100%. The session exited with zero live or detached processes and no cleanup errors. The socket directory was removed (`.build/tiger/build/final-preview-cleanup.json`).

## Independent face refinement

The original implementation looked flat and its caption fell two pixels too low in the matched regular Cancel frame. The revised shared painter uses independently drawn rounded contours, separate rim and cap shading, a layered translucent highlight and a shallow contact shadow. Held ordinary buttons use the accent face. The licensed DejaVu Sans substitute is now selected at the correct small and regular sizes. Ordinary legacy Gorm controls with a contents mask and no alternate content also receive the face.

The original Intel replay passed again before the redraw (35 live-reference comparisons). On the same matched gray backing, the mean absolute RGB channel error for regular Cancel fell from 24.51 to 9.02 and then 8.59. The final 1× crop is byte-identical to that second refined regular Cancel crop. Its strict original comparison still fails.

| Role and state | Differing pixels | Maximum channel error |
| --- | ---: | ---: |
| Regular Cancel idle | 1,900 / 4,080 | 221 |
| Regular Cancel held | 1,966 / 4,080 | 239 |
| Small Cancel idle | 1,213 / 2,516 | 235 |

The font substitution initially truncated Take Screenshot in the real Workspace panel. The final refinement retains the caller's font allocation for image-and-title buttons. Both full captions and icons are visible at 200%. Appearance's legacy Set Font button now switches in place, opens its existing font panel on the first and repeated click, and returns to its original rectangular appearance without altering the saved font. Sharing opened repeatedly, and mouse Cancel and Escape preserved the hostname and service selections.

The exact published package SHA-256 is `4eeba1b2b307565aa572780c8870dfc673a996bcf27d95aee143b8b50b8bcb83`. It passed the manifest (8,434 file hashes) and asset checks, retained the latest Language & Text and Bluetooth release binaries and resources, and opened through `Review.command` with 1,987 MiB available at the storage check. The changed runtime entry is `native-ui/Aqua.theme/Aqua` and its manifest record.

| Sampled restored NEXTSTEP button regions | 100% | 125% | 150% | 175% | 200% |
| --- | ---: | ---: | ---: | ---: | ---: |
| GNUstep | 0 / 25,280 | 0 / 39,200 | 0 / 57,120 | 0 / 77,840 | 0 / 101,120 |
| GTK 3 | 0 / 9,870 | 380 / 15,288 | 0 / 22,528 | 479 / 30,414 | 0 / 39,480 |
| GTK 4 | 0 / 10,374 | 0 / 16,068 | 47 / 23,744 | 74 / 31,968 | 0 / 41,496 |
| Qt 6 | 0 / 11,214 | 0 / 17,368 | 0 / 25,600 | 0 / 34,558 | 0 / 44,856 |

The four stock fixtures ran sequentially, preserved unsaved text and each delivered one pointer Cancel and one Return Save without additional callbacks from a disabled button or shell change. GTK 3 and GTK 4 retain fractional-scale restoration differences, and the foreign auto-sizing can preserve an expanded window width. GTK 4 shows the adjacent default Save blue while Cancel is held, Qt can promote Cancel to the default after a click, and the original default-pause and focus behavior still requires qualification. Qt logged a stale device-pixel-ratio diagnostic during scale changes.

The actual 200% desktop is `.build/tiger/build/redraw3/final-aqua-200.png`. The native crop, density contact sheets, action evidence and strict comparison logs are in that same directory. The private matched comparison in `.build/tiger/build/redraw2/matched-reference-comparison.png` shows the original reference and the successive independent draws. Session `macbook-preview-sq0ij4bd` exited with no live or detached processes, no errors and its socket directory removed. The receipt is `.build/tiger/build/redraw3/cleanup.json`. The guest had 1.6 GiB available after cleanup.

All product pixel equality, complete callback and accessibility behavior, native backing scale comparisons and cumulative toolkit routes remain open until their installed tests pass. The stock matrix currently reports 44 roles × 5 toolkits, 217 open and 3 absent.

### Further independent drawing trials

Three subsequent internal trials corrected compact control geometry, caption
positioning, surface lighting and focus. The open Go fonts improved the native
caption comparison, while the separately evaluated Luxi faces scored worse.
Both Go faces and their original BSD license are pinned by the asset gate.
The third trial (`8293cb6e92fdd62d777ade5451794b0f9695143607697045b0845a882383b9f6`)
produced these 1× comparisons on the normal packaged desktop:

| Role and state | Different pixels | Mean absolute RGB channel error |
| --- | ---: | ---: |
| Regular Cancel idle | 1,848 / 4,080 | 4.350 |
| Regular Cancel held | 1,958 / 4,080 | 5.803 |
| Regular Cancel disabled | 1,972 / 4,080 | 3.371 |
| Small Cancel idle | 1,184 / 2,516 | 6.060 |
| Small Cancel held | 1,239 / 2,516 | 9.341 |
| Small Cancel disabled | 1,205 / 2,516 | 3.994 |
| Small OK held default | 1,241 / 2,516 | 8.317 |

The same native window's restored NEXTSTEP control region had zero differences
across 27,666 pixels at 100%. Native Cancel and Return delivered the expected
callbacks at both 100% and 200%. Disabled controls delivered none. The original
comparison remains a strict failure. Session `macbook-preview-p25ce0gw` left
no live or detached processes and removed its socket. The previous cumulative
review package was restored, and the trial captures, comparisons and receipts
are retained in `.build/tiger/face-research/candidate3`.

Two later internal trials carried forward the accepted Sound package and
improved the compact end lighting and regular caption weight. Neither embedded
reference artwork nor the original typeface. The latest trial
(`14a79fc1c3e18ab8c32c55239d02dba5ad5225fa6a640e9636aa57e13a4b2a65`)
reduced regular Cancel's mean absolute channel error to 4.057 and maximum
channel error to 106. The compact Cancel mean error was 5.959. The strict gates
still found 1,847/4,080 and 1,193/2,516 differing pixels, respectively.

Both English and Japanese, Chinese and German button captions were exercised
on the actual cumulative desktop. Each matched-focus NEXTSTEP restoration had
zero differing pixels in the 27,666-pixel control region. The action logs showed
the intended native clicks and Return dispatches and disabled controls remained
inert. Sound's previously qualified runtime remained installed in the cumulative
candidate and its pane opened normally. The internal comparison evidence is
under `.build/tiger/face-research/candidate4` and `candidate5`. Both sessions
exited cleanly and the exact accepted Sound archive was restored after the
failed pixel comparisons.

A final caption consistency trial
(`e7f562bdf6e9ceeead735e6ea3d55eabfca15501f88a152ccd38aea48c547941`)
lowered the regular held state's mean error to 5.266, and the regular
held-default state's to 8.205. The idle errors were unchanged. The normal
preview's bounded cleanup reclaimed 3,048 MiB before starting the desktop.
The same native instances again restored 27,666 control pixels exactly after
returning to NEXTSTEP with matched focus. The latest regular idle, held and
compact idle original comparisons still returned failure, with 1,847, 1,965
and 1,193 differing pixels respectively. The evidence and cleanup receipt are
retained under `.build/tiger/face-research/candidate6`. The accepted Sound
archive remains the published cumulative package.

### Deterministic procedural renderer

The button face, pressed and default colors, shadow and focus halo now use
`Libraries/NativeUI/Tiger/TigerPushButton.c`. The C renderer evaluates the
independently authored rounded geometry and lighting on a four-by-four sample
grid per device pixel. It composites fixed-point premultiplied RGBA and emits
eight-bit pixels in display order. The shared AppKit theme aligns the output
to the physical backing bounds and draws it at the native backing density.
Captions and their accessibility, tracking, default-button and focus semantics
continue through the ordinary `NSButtonCell` paths.

The raster test covers 100%, 125%, 150%, 175% and 200% scales, nonintegral
origins, regular and small geometry, disabled, pressed, focused and pulse
palettes, repeatability, premultiplied alpha, and constrained inputs. The
artwork is generated from source geometry and lighting parameters, with the
existing independently licensed Go caption fonts. Installed graphical
qualification and strict original comparison remain separate acceptance gates.

The optimized native host and Linux guest tests produced the same five-density
RGBA checksum, `89b8dc88d0e2a1d7`. The host address and undefined-behavior
sanitizer checks also passed. The native blank-bezel diagnostic compared the
generated pixels to the actual backing and compositor output. It matched
byte-for-byte at 100%, 125%, 150% and 200%. At 175%, a 169×60 regular
face and a 120×50 compact face also matched their generated pixels exactly
when the surface viewport and output rectangle had equal physical dimensions.
At another window position, the compositor mapped the 333-pixel-high viewport
into 332 output pixels and introduced visible resampling. The position-dependent
compositor rounding is still open.

The final raster candidate
(`16d3a8e59dcef36de8f9a17989826869f0adec4b3dd37e99b425a45f72740dd7`)
renders embedded controls using the drawing context's actual backing density.
GTK 4 invalidates its cached button snapshots when that density changes.
The ordinary preview opened with 2,753 MiB free and exercised the native,
GTK 3, GTK 4 and Qt Widgets fixtures sequentially at all five densities.
Their stock actions, disabled-button inertness, unsaved editable text and
live return to NEXTSTEP were observed. GTK 3 retains a thin default-button
allocation edge at 125% and 175%. Qt reported its existing transient
device-pixel-ratio diagnostic. The actual Appearance font panel opened,
responded to the repeated Set Font control, and closed with the original
font and shell selection restored.

The strict 1× original-reference comparison still failed. The regular idle
button differed at 1,811 of 4,080 pixels, with a maximum channel error of
106. The candidate remains a development artifact under
`.build/tiger/face-research/raster-candidate3`.
The accepted Date & Time cumulative package
(`35534a52cb377d697f5fb99eed99580209d70ac59666702b302f49c13f4cb267`)
was restored through the established updater after all preview sessions
completed cleanly.

## Installed fitted Cancel integration

The independently fitted idle regular Cancel renderer is integrated in
`Libraries/NativeUI/Tiger/Fitted` and called by the shared Tiger AppKit theme.
The host replays at the native and embedded neutral backing values (170 and
168) each have zero differing pixels at 100%. The deterministic C raster
reconstructs each logical anchor exactly at 125%, 150%, 175% and 200%.

The fourth cumulative package (`9043652cc3135cd34dd7a5d6f522c03414a471f9a4127869f8cfa9ede677271e`)
uses the fitted runtime and the compositor correction for matching native
client viewport and physical output extents. It passed the package manifest
and Tiger asset gate. The measured idle captures below compare actual device
pixels with the independent C rendering, whose 1× reference was separately
verified through the original replay.

| Actual device pixels differing | 100% | 125% | 150% | 175% | 200% |
| --- | ---: | ---: | ---: | ---: | ---: |
| GNUstep, captures before the accessibility menu trial | 0 | 0 | 0 | 0 | 0 |
| GTK 3 | 0 | 0 | 0 | 0 | 0 |
| GTK 4 | 0 | 2,366 | 0 | 3,798 | 0 |
| Qt Widgets, corrected physical crop coordinates | 0 | 0 | 0 | 0 | 0 |

GNUstep's 100% figure is its return-to-100% idle frame. The post-menu native
captures cannot qualify the button because the application cell menu stayed
visible. The GTK 4 fractions map the native bitmap through the logical
allocation and interpolate the rows. The revised texture mapping must be
qualified in a rebuilt package. The original held Cancel state also remains
different (2,499 of 4,080 pixels in the third installed candidate). Idle
appearance and state parity therefore remain separate requirements.

The fourth review qualified TextEdit's pointer and Escape cancellation and
the stock distribution Mousepad application's accessibility cancellation at
all five densities. The exact package retained ordinary action and AppKit
provider traces in all four available toolkits. The full qualification
remains incomplete. See the latest measured status and remaining routes in
[`newstep.md`](../newstep.md#installed-fitted-renderer-integration). The
native framebuffer evidence, original comparisons and cleanup receipt are in
`.build/tiger/integration/installed/attempt-20261221-183529-85c689/`.

### Four-state installed comparison

The later cumulative package `9ffcf3426def15c40721e9d7864395dd0a8fd3d64adce805a3579cb6fc3946c6`
completed the normal installed review with clean teardown. Its device-framebuffer
comparisons for idle, held, disabled and focused Cancel are zero at all six
measured density cases in GNUstep, GTK3, GTK4 and Qt Widgets. The 100% frames
also individually match the actual Tiger reference for each state. Above
100%, the device images match the independently fitted high-density renderer,
which reconstructs the corresponding original 1× anchors exactly.

All 398 required routes across the four available toolkits passed. The full
five-toolkit matrix still has 96 open GTK2 routes pending qualification of
the Xwayland backend. Results, native screenshots, pixel-difference images
and cleanup are in `.build/tiger/integration/installed/attempt-20261221-202653-616296/`.

### Final regular Cancel qualification

The final published package `7bf61d8b73d84abdcdd6c9ea2217bbc7b90ef78cc4cf6a99b8038b3cac4e9dec`
passed all 494 required installed routes (GNUstep 109, GTK2 96, GTK3 97,
GTK4 96 and Qt Widgets 96). The original reference, deterministic fitting,
host checks, package manifest, asset audit and ordinary desktop review
also passed. The finalizer verified identical runtime and execution inputs
for the previously recorded four-toolkit observations and the final package.
The final package completed a new native GNUstep and real-application review.

All four measured states across all five densities and the return to 100%
matched the independent device-resolution renderer with zero differing
pixels. At 100%, the four measured states also matched the actual Tiger
reference pixel for pixel. Higher-density logical reconstruction matched
the corresponding 1× anchor exactly.

Pointer cancellation, keyboard cancellation, focus, accessibility, context
menus, tooltips, default Return, lifetime and appearance transitions passed
the applicable installed checks. Repeated pointer Cancel and Escape in the
real TextEdit close confirmation retained the unsaved document at normal
and high density. The original desktop settings were restored and both
normal preview sessions completed cleanly.

The final receipt is `.build/tiger/integration/final-qualification/qualification-receipt.json`.
Actual native state crops at all five device resolutions are presented in
`.build/tiger/integration/native-cancel-final.png`. The unscaled real TextEdit
alert screenshots are in `.build/tiger/integration/exploratory/`. For the
qualification method and scope, see [Completed regular Cancel qualification](../newstep.md#completed-regular-cancel-qualification).
