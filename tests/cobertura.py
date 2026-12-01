"""Referencia inicial auditada: porcentajes de líneas y ramas, medidos por separado."""
import json
from pathlib import Path

totales = json.loads(Path('coverage.json').read_text(encoding='utf-8'))['totals']
limites = {'percent_statements_covered': 50.24, 'percent_branches_covered': 45.53}
for campo, minimo in limites.items():
    valor = totales[campo]
    print(f'{campo}: {valor:.2f} % (mínimo {minimo:.2f} %)')
    if valor < minimo:
        raise SystemExit('Cobertura por debajo de la referencia auditada')
