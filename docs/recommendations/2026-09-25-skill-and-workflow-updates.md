# Skill and workflow updates from building the battle demo

**Date:** 2026-09-25
**Scope:** the sessions of 2026-09-24 and 25: the Bevy battlefield scene
(dream-loop rounds 1-5), then the playable battle
**Status:** findings and proposals only — no decisions recorded here. The
skills named live in the shared library; editing one changes it in every
project, so each proposal needs the user's approval.

## Findings and proposals

### 1. `using-dream-loop` assumes a web page; this was a native Bevy app

**Finding.** The skill's harness advice is all Playwright, page globals and
`page.evaluate`. For a native app its principles held, but every mechanism
had to be reinvented: a `--capture` flag, off-screen rendering, black-frame
retries, frame timing. The costliest failure was capturing the window.
macOS doesn't present a window started by an agent's background shell, so
screenshots came back black. That cost about eight runs and a wrong
diagnosis (volumetric fog, then TAA).

**Proposal.** Add a "native apps" section to `using-dream-loop`:
- render captures off-screen into an image, never the window;
- treat an all-black capture as a failure and retry it;
- wait for asset loading, not a frame count;
- give the app `--capture`, `--live --after --speed` and `--view` flags,
  so it can be checked at any moment of a running game;
- use the virtual clock to fast-forward;
- don't trust frame timings when the window isn't presented.

Link the encyclo cards `macos-background-window-black-capture`,
`macos-tcc-gui-capture-offscreen-metal` and
`live-capture-for-agent-verification`.

### 2. `dream-loop`: check that the display transforms match before round 1

**Finding.** Blender 5.2's AgX isn't Bevy's AgX: a 25-stop window in
E-Gamut against 16.5 stops with the AgXc matrices. Rounds 1-4 partly fitted
fog and grading to compensate for the difference before it was measured
with a chart of known values.

**Proposal.** When the target comes from a different renderer, render one
chart of known linear values through both display transforms before round
1, and calibrate or choose a shared transform then. Khronos PBR Neutral is
exact in both Blender and Bevy.

### 3. `dream-loop`: tell the judge to measure, and to say which renderer causes a gap

**Finding.** Judges that were asked for measurements gave the actionable
findings: region means, luminance percentiles, and a least-squares fit
showing the target as the current frame plus 29% haze. The same judges
also recommended things the engine contradicts, such as `unlit: true` for
the glows (Bevy's unlit path drops emission). Only checking each point
against the source caught that.

**Proposal.** Add to the judge prompt: "Back every claim with a
measurement, and say whether each gap is lighting, material or geometry."
Add to the workflow: verify each recommendation against the engine before
acting on it.

### 4. Search encyclo when something fails, not only at the start

**Finding.** The encyclo card `macos-tcc-gui-capture-offscreen-metal`
already described the black-capture problem and its fix. The operating
rules say to search encyclo at the start of a task, which I did; nothing
prompts a search when an unexpected failure appears mid-task, so I didn't.

**Proposal.** Extend the rules' encyclo guidance (§12, or the `encyclo`
skill's triggers) to "and again when a failure or symptom appears that you
don't understand at once". This is a rules-file change, so it needs the
user's sign-off.

### 5. git-bug: list all open issues before creating any

**Finding.** Reading the issue list through `head -20` hid six existing
demo sub-issues, and a duplicate set was created and later reconciled. The
encyclo card `git-bug-subcommand-discovery-traps` now records this.

**Proposal.** Add one line to `docs/git-bug-workflow.md`: read
`git-bug bug -s open` in full, and search for the work, before creating an
issue.

### 6. A recurring slip of mine: dead code written to silence warnings

**Finding.** Twice I added a pointless `const _` item so that an unused
import would compile, instead of deleting the import. Both were caught
before committing, but the rules forbid dead code.

**Proposal.** No skill change: an unused-import warning means delete the
import. This is recorded here so the pattern is visible.

## What worked, worth keeping

- **Pure functions with closures for the world** (route finders, sight
  tests) made the gameplay logic testable without Bevy. 119 tests, none
  needing a window.
- **Live captures at logged moments**, and crops of the minimap to see
  vehicles hidden under trees.
- **Edit scripts that validate every anchor before writing** (encyclo
  `scripted-edits-after-formatter`).
- **The user trying the controls, one question at a time**, caught what
  tests couldn't: trackpad gestures, key clashes, a card that flashed in
  the wrong corner.
