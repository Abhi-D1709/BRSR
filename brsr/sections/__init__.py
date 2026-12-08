from . import energy, ghg, hrtraining, remuneration, water, workforce

SECTIONS = {m.SECTION.name: m.SECTION for m in (workforce, remuneration, energy, water, ghg, hrtraining)}
