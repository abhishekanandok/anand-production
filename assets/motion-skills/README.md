# Motion skills (vendored)

Craft knowledge the production pipeline feeds to its planners and to the Remotion
scene writer. Each `SKILL.md` teaches one motion-graphics workflow (hooks, kinetic
typography, chart animation, maps, text-message stories, shot composition, ...).

| Source | License | Notes |
|---|---|---|
| [iart-ai/motion-skills](https://github.com/iart-ai/motion-skills) packs (`iart-ai/`) | MIT (see `iart-ai/LICENSE`) | 13 video-relevant packs; web-UI, freelance, WebGL, Manim and illustration packs left out |
| Studio-authored packs (`studio/`) | Part of this project | Written for this studio, same layout. `cartoon-comedy-skills`: `slapstick-chase-story` (rival-duo chase cartoon story craft, gag catalogue, originality and family-safe rules) and `cartoon-comic-timing` (anticipation/action/reaction, takes, staging, mickey-mousing score). |

Reviewed but not vendored:

- [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) (MIT): an agent toolkit of FFmpeg
  scripts, so its text would do nothing in our prompts. Its measured delivery rules are applied in code
  instead, with attribution: final-mix loudness -14 LUFS / true peak <= -1 dBTP plus a measured QA row
  (`backend/app/providers/ffmpeg/renderer.py`), vertical-app safe zones for burned captions and a caption
  font that covers the text's script (`backend/app/services/captions.py`).
- [elayadesign/ai-design-skills](https://github.com/elayadesign/ai-design-skills) (MIT): contains only
  `figma-designer` and `landing-page-design` (web/UI design); there is no design-to-motion skill in it.
- [debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio): AGPL-3.0, a full local voice app
  (cloning, dubbing). Not vendored: AGPL terms, a heavy local-model dependency, and voices stay on
  Gemini/Google TTS by design.

- [remotion-dev/skills](https://github.com/remotion-dev/skills): official Remotion agent skills; the repo
  has no license file, so its text is not copied here. Our own Remotion rules live in
  `backend/app/services/remotion_scene_writer.py`.
- [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) (Apache-2.0):
  product-promo shot cards built from web-page captures; its own attribution notes cards derived
  from commercial films without permission, so it is not used.

Templates pick skills by id `<pack>/<skill>` (see `backend/app/services/video_templates.py`).
