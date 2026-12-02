# Fortune Hub 4.5.3 — The Adventurer Update

Visual refinement of the playable profile character, based on the complete 4.5.2 Atelier archive. No database migration or new API keys. All 40 item IDs, prices, unlock rules and equipment slots remain unchanged.

## Changes
- Original vector character: angular three-quarter facial planes, asymmetric layered hair, brows, iris highlights, ears, a subtle smile, shaded neck and hands.
- Tailored travel tunic with contrasting seams, diagonal leather strap, belt, pouch, layered trousers and leather boots. Neutral under-armor clothing avoids green sleeves in other sets.
- Helmet-specific hair occlusion; equipment and grip attachment coordinates remain compatible with Atelier. All eight cosmetic slots remain supported.
- Subtle breathing scales about the ground pivot; the weapon and hand share the same transform. Independent blink layers. Motion can be disabled using existing settings and OS reduced-motion preference.
- Cache version 453 and matching production embedded JS; no remote art or runtime libraries.

## References used as general design guidance (no copied art)
- Riot Games, Clarity in League: https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/
- Godot, Cutout animation: https://docs.godotengine.org/en/stable/tutorials/animation/cutout_animation.html
- Community feedback on idle motion: https://www.reddit.com/r/PixelArtTutorials/comments/1vu7a7d/my_3rd_character_idle_animation_feedback/

## Installation
1. Back up the entire BotHost database and `/app/data` before updating.
2. Extract ZIP to the root of the GitHub repository, replace the existing project files and commit.
3. Rebuild on BotHost. Close and reopen the Mini App. Verify the header says 4.5.3.
4. Check your saved loadout and try the three sets. No purchase is required for previews.

## Tests
- `python -m unittest discover`: 153 tests on the unchanged server logic.
- All seven `test_*.js` scripts passed (including 200,000 simulated Destiny draws).
- `python browser_smoke453.py`: isolated production renderer, all 40 individual items + 336 head/body/hand combinations, 301 grip checks, animation ground anchor and blink, motion disable and reduced-motion checks.
- `python browser_smoke451.py`: signed local HTTP integration, RPG activation, purchase, equip, preset, quest, list and title; inspection/try-on of 40 items, 3 sets and 3 themes at 320/390/1280 px. No wallet mutation on preview.

Limitations: 2D SVG with layered geometry and simple CSS motion, not a fully skeletal 3D rig. Geometric checks are not proof that every overlapping item is aesthetically perfect. Physical Telegram devices, real BotHost deployment, real Steam/Anixart requests and FPS are not tested by this visual release. The existing database and personal CSV are not in the ZIP.
