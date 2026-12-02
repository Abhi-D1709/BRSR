from . import energy, ghg, remuneration, water

SECTIONS = {m.SECTION.name: m.SECTION for m in (remuneration, energy, water, ghg)}
