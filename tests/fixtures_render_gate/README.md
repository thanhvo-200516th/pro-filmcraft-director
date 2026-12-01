# fixtures_render_gate: real-run crops for the render gate

Provenance: cropped (not re-rendered) from the v10.0.0 demo run `pfd_work/demo_v10` (a 40.8 s, 1080x1920 60 fps Look S master whose
old compile gate said DONE_WITH_CONCERNS) on 2026-11-30. These are the three defects a viewer saw in that run and the old gate
let through, plus one clean passage. Nothing here is synthesized; `build_fixtures.py` rebuilds every file from the demo folder.

| case | master time | what is wrong in the real master | gate rule that must reject it |
|---|---|---|---|
| `d1_low_contrast_7p5` | 7.5 s, scene S03 (P, light paper) | white caption "media tai" on a near-white paper world, contrast about 1.4:1 | R2a.contrast_rendered |
| `d2_numeral_collision_28p2` | 28.2 s, scene S09 (S) | caption "studio va do bong" drawn across the S numeral "2" (planner default anchor 540, 520, size 300) | R1a.text_clear_exact |
| `d3_text_over_cap_38p2` | 38.2 s, scene S12B (A2) | caption "Binh luan / PROMPT" over the dropper cap of the product | R1b.text_clear_measured |
| `clean_5p4` | 5.4 s, scene S02 (B) | none: "chup voi" over a dark world, above the head, inside the safe zone | passes R2a, R1a, R1b |

Files per case (all small, total about 0.25 MB):

- `<case>_master.mp4` : 0.5 s of the delivered master, 540x960, 30 fps, no audio (R2a measures master pixels). d1, d2, clean only.
- `<case>_segment.mp4` : 0.5 s of the cached scene segment (no plates, no grain), 540x960, 30 fps. d3 and clean only (R1b measures segments).
- `<case>_plate_alpha.png` : the alpha channel of the kinetic plate frame drawn at that instant, full plate resolution.
- `meta.json` : the time, the frame index inside the crop (`frame_in_crop`), the scene mode and the overlay placement
  (`at, dur, cx, cy, orig_w, orig_h`) from the run's `overlays_final.json` / `scenes_final.json`.

The crop frames are upscaled to 1080x1920 by the tests; the gate functions (`render_checks.word_contrasts`, `exact_hit`,
`product_layers_at`, `face_layer_at`, `occupancy.exact_bitfield`) then run on the real pixels and the real plate ink. Audio is not
included. The tests live in `tests/test_render_checks.py` (`test_real_*`) and are mandatory: they never skip.
