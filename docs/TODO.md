# NEXTSPACE follow-ups

## NSDatePicker analog clock

**Deferred by request.** The latest private redraw (P05) matches **84.68%**
of the 122 × 123 face exactly at 1× (12,707 of 15,006 pixels). This is the
interim baseline. The accepted preview was restored after testing.

- [ ] **Finish the dial.** Each of the three backgrounds has 2,299 differing
  pixels, mainly around the numerals, ticks and rim. The largest channel
  difference is 37. All 24 full-control failures include the dial. The other
  98 Tiger comparisons pass.
- [ ] **Speed up Date & Time opening.** At 175%, the pane took 2.23 seconds
  from click to visible dial. Profile the tab view and pane transition
  separately from the face. An offline first draw of the tab view alone
  took about 920 ms at that scale.
- [ ] **Retest dragging through twelve.** The six installed visits showed
  first hand movement in 11.7–26.9 ms. A separate 175% drag showed no
  movement. Reproduce the angle crossing with the actual dial center.
  The saved click landed near 358.5° with the minute hand near 1°.
  Tiger and the current cell both use a straight angle difference there.

Tiger 10.4.5 AppKit loads `NSDatePickerClockFace` as a finished image and
draws the hands and hub separately. Binary replay matched five reference
backgrounds exactly. The independent drawing already matches transparency
everywhere. Revisit the opaque artwork with project-owned geometry and
lettering. Keep Apple resources out of the implementation and packages.

When resuming, use the [stock date picker workflow](newstep.md#stock-date-pickers-qualification-open)
and `Tests/Tiger/fit-control.py`. Keep the zero-difference checks for all
44 materials and 122 direct Tiger comparisons. Repeat the 366 native device
comparisons and 90 behavior checks at 100%, 125%, 150%, 175%, 200% and back
to 100%. The native checks already passed against the generated renders.

Private evidence lives in `.build/tiger/fitting/date-picker/optical-geometry/`.
See `delivery/release.json`, `binary-reassessment/tiger-binary-recheck.json`
and `binary-reassessment/hand-boundary.json`.
