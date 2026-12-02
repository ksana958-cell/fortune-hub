"""Rebuild the embedded production bundle from the three Studio source modules."""
from pathlib import Path
p=Path(__file__).parent
(p/'advancement.js').write_text((p/'advancement_core.js').read_text().replace('/* INSERT CHARACTER RIG */\n',(p/'character_rig.js').read_text()))
app=p/'app.js';s=app.read_text();start=s.index('/* BEGIN embedded advancement.js */');end=s.index('/* END embedded advancement.js */',start)+len('/* END embedded advancement.js */')
block='/* BEGIN embedded advancement.js */\n'+ '\n'.join((p/f).read_text().strip() for f in ('studio_model.js','studio_ui.js','advancement.js'))+'\n/* END embedded advancement.js */';app.write_text(s[:start]+block+s[end:])
