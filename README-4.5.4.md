# Fortune Hub 4.5.4 — Signature Update

Visual refinement of the 4.5.3 Adventurer release. No change to RPG data, economy, prices, item IDs, profile schema or synchronization protocol 450. No new dependencies or API keys. All artwork is original local SVG geometry.

## Art direction
- Matte authored colour planes for skin and cloth instead of applying the same metallic gradient to every polygon. More restrained face, shaped eyebrows and eye contours, calmer smile, distinctive hair silhouette, asymmetric tunic hem and emerald compass clasp.
- Three quieter layered environments with local lighting, atmospheric depth, and a redesigned display platform. Purchased background models retain their IDs and use the new scene geometry.
- Lower body is stationary, while the upper rig and cape breathe by a synchronized sub-pixel translation in SVG coordinates. Weapon, grip, torso, face and headgear retain relative alignment. Cloaks and wings render behind the lower body; scarf front remains above torso. Eyes have separate blink layers. Crystal helmet moved upward to expose eyes.
- Existing motion-off and reduced-motion behavior preserved. Updated cache version 454, including production embedded script and CSS.

Design guidance (no copied artwork):
- Valve, Dota 2 Workshop Character Art Guide: https://help.steampowered.com/en/faqs/view/0688-7692-4D5A-1935
- Riot Games, Clarity in League: https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/
- Riot Games, Character Art: https://www.riotgames.com/en/artedu/character-art
- Community feedback on grounded idle motion: https://www.reddit.com/r/PixelArt/comments/1l4qmv3/
- Community feedback on silhouette and contrast: https://www.reddit.com/r/PixelArt/comments/164d7ws/

## Install
Back up BotHost database and /app/data. Extract the entire archive into the existing GitHub repository root, commit changes, rebuild on BotHost. Close and reopen the Telegram Mini App, verify 4.5.4 in the header. Do not delete the data directory. No migration needed. The previous edition's saved equipment is compatible.

## Verification
- Python: `python -m unittest discover -q` — 153 tests passed.
- Node: five test files (`test*.js`), seven named groups of assertions, including 200,000 Destiny draws — passed.
- `python browser_smoke454.py` — actual production renderer: 376 combinations, 301 static grip checks, 120 item/theme checks for gradient IDs and references, 35 sampled animation phases across seven hand items. No errors. Fixed lower body, synchronized cape, blink and reduced-motion checks passed.
- `python browser_smoke451.py` — signed local HTTP integration; see final release test note below.

Limitations: 2D SVG with simple layered animation, not full skeletal 3D. Aesthetic judgment is subjective; numeric regression checks establish geometry and behavior, not an objectively perfect character. Physical Telegram clients, production BotHost, real external APIs and frame rate are not verified. No personal CSV, database or credentials included.

Final integration result: passed. Tested all 40 detail dialogs and direct try-ons, 3 sets, 3 themes at 320/390/1280 px, purchase/equip/preset/quest/profile, and no wallet mutation during previews. During development a cape layering regression and out-of-bounds backgrounds were found and corrected; the final repeat passed.
