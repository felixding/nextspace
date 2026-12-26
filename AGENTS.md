# NEXTSPACE working rules

## Project filesystem boundary

Keep all filesystem changes inside `/Users/felixding/projects/nextspace`. Get
the user's explicit approval before any operation that would write outside
that folder, including through scripts or symlinks. This applies to preview
commands, storage cleanup, and moving or archiving build outputs. If a required
step crosses this boundary, report the blocker and wait for approval.

## One consistent workflow for user review and testing

Whenever the user is asked to review or test work, reuse the established preview
setup, update workflow and launch entry point. This applies to every NEXTSPACE
change across all components and features.

- Review the VM as a normal NEXTSPACE installation. Use the same interface,
  wording, and workflows a Linux user sees. Keep host and VM details in the
  preview tooling.
- Use this Mac’s existing `nextspace-gui` Lima VM for agent integration,
  regression testing and user review.
  Run agent tests in the background with `NEXTSPACE_REVIEW_BACKGROUND=1`
  and the usual `./Review.command`. Use guest input and guest screenshots
  for the ordinary desktop checks. Keep the Mac's focus, keyboard, pointer,
  display and Spaces with the user throughout testing, including VM starts
  and density changes. Reserve a visible window for the user's manual review.
  Consolidate changes from every component into one preview package. Do not
  create, clone or maintain a second test VM for another feature, toolkit,
  renderer or benchmark.
- Keep the user's commands, public filenames, installation paths and VM identity
  stable across features and revisions.
- Do not report NEXTSPACE work as done or ready until you personally test the
  exact delivered build in the local preview VM. Run
  `./Review.command`, confirm the storage check passes and the
  desktop opens, then exercise the requested change. If you cannot access that
  VM or complete any of these checks, report the blocker and leave the result
  unverified.
- The agent owns regression testing before handoff. User review is for judging
  the experience, not finding basic functional failures. Verify ordinary first
  clicks, repeated interactions, focus and cancellation in the complete desktop
  at the relevant display densities. Assisted focus and isolated API checks do
  not establish ordinary interaction readiness.
- Before handoff, personally use the packaged preview through its normal
  graphical launcher. Observe the screen after each interaction, including
  clicking the same control while its panel is open, selecting page text,
  scrolling, resizing and zooming. Investigate every visible defect. Scripted
  pass counts and selected screenshots cannot substitute for this exploratory
  review or establish that the whole experience works.
- Run one graphical workload at a time. Wait for its process and cleanup
  receipt before starting another GUI fixture, preview session or build in the
  review VM; do not infer completion from a yielded command.
- Firefox automation fixtures must explicitly disable `focusmanager.testmode`;
  Marionette enables it by default. The final desktop gate must use ordinary
  browsers without automation ports or focus overrides.
- Keep internal build directories, feature names, adapter names and runtime
  hashes out of the user's required handoff steps. A new feature must not
  introduce another download location, extraction directory or launch command.
- Preserve the user's existing installation, VM disk and test state during
  ordinary updates.
- Explain what changed and what to try, using the established workflow. Honor
  requested pauses so the user can review and test before development resumes.

The current operational paths and exact commands are recorded in
`docs/MacBook-Preview.md`. Existing feature wording in an artifact filename is
historical; it does not restrict this project-wide review/testing rule or
justify a new handoff procedure for the next feature.

The user-requested launcher is `Review.command` at the project root. Double-click
it in Finder or run `./Review.command` from the checkout. It delegates to
`Tests/Lima/Review.command`. The existing VM and
preview support directory are stored under the ignored `.build/lima-home` and
`.build/preview-support` paths. Preserve this entry point for all future
review/test handoffs and refresh the existing archive and SHA-256 sidecar.

Before each handoff, verify that the established delivery artifact contains the
newly qualified result and passes its manifest checks. If an unavoidable
migration requires changing the user-facing workflow, explain why and obtain
the user's agreement first.

## Aqua control artwork and verification

- Use original Tiger screenshots for visual reference, pixel-difference
  measurement, and development of independently authored control designs.
  The user has researched this approach and considers independently written
  rendering code acceptable.
- The user explicitly confirmed permission to reproduce Apple's exact Tiger
  button design in NEXTSPACE using independently authored rendering code.
  This is the same design authorization recorded in the AquaOS Tiger plan.
- Draw the controls with project-owned code. Keep Apple's artwork, fonts,
  extracted resources and converted or encoded artwork out of the
  implementation and distributed packages. Keep reference material under
  the ignored `.build/tiger` directory.
- The user authorizes routine reference analysis, screenshot comparisons,
  and numerical optimization of independently designed controls. Proceed
  with those development steps without repeatedly requesting permission.
- Keep the runtime deterministic and support HiDPI and fractional display
  scaling. Development-time optimization tools may be used offline.

## Writing

Do not insert spaces between CJK characters and adjacent English letters or
digits. Check this before sending user-facing text.
