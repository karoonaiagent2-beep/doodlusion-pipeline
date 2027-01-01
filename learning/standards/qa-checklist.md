# QA checklist (v1, 2026-12-08)

Used in every post-production review. A = checked automatically by `pipeline/learning_dashboard.py`
(SPEC_CHECKS, keep in step with this list); M = checked by the learning run by reading the spec / preview.
Changes only via PR.

`engine: flow` clips (moving graphics, the channel style since 2027-01-02): only items 8, 9, 10, 13, 13c, 16, 17, 18, 19 and 20
apply, plus: the last frame runs into the first without a jump. Music there is the repo's ambient generator
(recorded instruments from the MIT-licensed FluidR3 soundfont).

## Spec (A)
1. Duration 25-35 s.
2. Hook caption first, style hook, max 6 words, matches what is on screen at second 0.
3. 2-4 step captions, 2-6 words each.
4. Reveal line (style hook), max 6 words.
5. CTA asks for a comment (question or "below"/"comment"), never "follow".
6. No emoji in captions (the caption font has none).
7. `render.style` = stopmotion.
8. YouTube title max 60 characters.
9. YouTube: 3-8 hashtags. Facebook caption: max 5 hashtags and no links (Meta for Creators, K-2026-12-10-02).

## Content (M)
10. Facts are true: nothing claims a drawing is something it is not (no "real hole", no fake process).
    Line claims match the drawing, checked against the renderer pattern or a preview frame, not only the text:
    `bulge` draws bent lines, a circle outline and shading, so never "no curves", "0 bends", "only straight lines",
    "no circle" or "ruler only" there. Straight-line claims are fine on `stringfan` (K-2026-12-22-04).
11. Not a near-copy of an earlier clip: different type, or a different angle/question than the last 2 of that type
    (state.history).
12. Something specific to this clip (playbook P4).
13. Facebook post text has no YouTube-only tags (#shorts): automatic once I-2026-12-08-04 is merged.
13b. `render.ending` differs from the other clip of the day and from the previous clip of the same type.
13c. The drawing is not a repeat of any posted clip: `pipeline/image_guard.py check` passes (another ink colour alone is
    still the same picture; user rule 2026-12-20).

## Video and sound (M, when a preview was downloaded; at most 1 clip per day)
14. First frame is the finished drawing; last frame matches the first (loop).
15. Captions inside the safe band (14%-74% of height), readable, not covering the illusion's centre.
16. No visual artifacts: torn lines, flicker, blank frames, frozen hand, wrong aspect.
17. Music starts and ends cleanly, no clipping; no audio silence gaps.

## Compliance (M)
18. No third-party music, characters, logos or artwork. Music is the repo's own procedural track (synthwave, house or jazz, rotated by slot,
    PR #13), or a file the user put in `music/`; never a commercial or library track.
19. Post text never says the clip is hand-drawn or "I drew": the renderer draws it (3 YouTube descriptions and 1
    Facebook caption from 4-5 Dec say so, K-2026-12-08-06). "Pencil lines" as a style word is allowed; "I drew",
    "hand-drawn", "my paper" and "just pencil" are not (K-2026-12-09-03).
20. Not "emotionally manipulative" or misleading (YouTube inauthentic-content policy, K-2026-12-08-01).
