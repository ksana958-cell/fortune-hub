# Fortune Hub 4.5.2 — Atelier Update

Visual-only upgrade based on 4.5.1 Forge Update. Replace repository files and rebuild on BotHost. Keep `/app/data` and all existing environment variables; take a full database backup before rebuilding. No new API keys or database migration. Catalog IDs, prices, unlock rules, ownership, wallet and progression code remain unchanged.

## Art direction
- Original SVG artwork. No imported game art or external image dependencies.
- Distinct silhouettes for the three blades, five armor pieces, four premium headpieces, four capes, two wing sets, four auras, five frames; additional details for the remaining items.
- Consistent upper-left highlights, material gradients with unique local SVG IDs, and darker edges.
- Three independent environmental scenes; unlockable backgrounds add their own landmarks.
- Shop uses larger images, consistent cards and a magnified item detail dialog with non-mutating try-on. Same item geometry appears on the avatar.
- The original 2D rig is retained for compatibility; it is not a 3D model or individually hand-painted raster art.

## Research
- Riot Games, Clarity in League: https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/
- GameArt community, inventory feedback: https://www.reddit.com/r/GameArt/comments/1wmewhq/finally_stopped_procrastinating_to_draw_inventory/
- GameArt community, inventory pixel consistency: https://www.reddit.com/r/GameArt/comments/1vnhoum/how_can_i_improve_my_game_inventory_menu/
- Item silhouette and lighting at small sizes: https://blog.makko.ai/item-icons-that-read-small/

## Verification
- Python unittest discovery: 153 tests passed.
- Seven JS test files passed, including 200,000 simulated wheel draws.
- Chromium signed local HTTP RPG/Forge scenario: 40 icons within SVG bounds, 40 direct try-ons and 40 detail-dialog try-ons, three full outfits, seven hand anchor bounding-box checks, three themes and 320/390/1280px widths. Wallet and equipment unchanged on try-on. Existing RPG activation, purchase, equip, preset, quest, title and tree passed.
- Existing browser rating, Destiny, navigation and RPG scenarios passed. Stability script printed success for its assertions but the combined runner timed out during/after that script; clean exit for that script is not confirmed.
- Node visual integrity test: 40 distinct rendered geometries after normalizing unique SVG IDs and removing the item label; 135 distinct gradient IDs and all references valid.
- Initial out-of-bounds backgrounds corrected and browser assertions passed on re-run.
- No live deployment, physical Telegram WebView, external API or FPS benchmark. Visual aesthetic is subjective; no claim of universal appeal or commercial conversion.

## Source changes
`advancement.js` (and its embedded production copy in `app.js`), `advancement.css`, version labels/cache busting, browser test URLs and new detail-dialog assertions. `advancement.py`, `rpg_content.py`, `storage.py`, `stability.py`, Steam/Anixart modules and Dockerfile remain byte-identical to 4.5.1. `main.py` changes only cache version whitelist. No personal data is included.
