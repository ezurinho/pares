#!/usr/bin/env python3
"""Fail when primary user-facing copy contains Spanish words.

Historical planning/reference documents and localization resources are not
part of this gate: it only reads the files listed below.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ['README.md', 'CHANGELOG.md', 'src/pares/backtest/positive_control.py', 'src/pares/commands/data.py', 'src/pares/commands/stability.py', 'src/pares/commands/walkforward.py', 'src/pares/commands/evidence.py', 'src/pares/commands/screen.py', 'src/pares/shadow.py', 'src/pares/evidence.py']
STRONG = {'números', 'objetivos', 'senales', 'usuarios', 'ajuste', 'página', 'estrategia', 'configuración', 'mientras', 'gráficos', 'ordenes', 'veces', 'grafico', 'pagina', 'objetivo', 'teclado', 'usuario', 'versión', 'resultados', 'aunque', 'porque', 'guardar', 'archivos', 'configuracion', 'desde', 'numeros', 'señal', 'compra', 'gráfico', 'función', 'precios', 'carreras', 'senal', 'señales', 'ejecución', 'velocidad', 'análisis', 'funcion', 'histórico', 'segun', 'ajustes', 'estrategias', 'número', 'despues', 'páginas', 'carrera', 'resultado', 'seguridad', 'siempre', 'puede', 'también', 'ejecucion', 'cuentas', 'hasta', 'instalación', 'tambien', 'proyecto', 'según', 'numero', 'cuenta', 'después', 'venta', 'paginas', 'órdenes', 'graficos', 'archivo', 'instalacion', 'ventana', 'precio', 'aplicación', 'inventario', 'generado', 'resumen', 'reporte', 'grupo', 'registrados'}
WORDS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
failures = []
for relative in FILES:
    path = ROOT / relative
    if not path.exists():
        continue
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        # A parser may need an old Spanish label to read archived logs; the
        # line says so and the word never reaches a user.
        if "# english-ok" in line:
            continue
        hits = sorted({word.lower() for word in WORDS.findall(line)} & STRONG)
        if hits:
            failures.append(f"{relative}:{number}: Spanish {', '.join(hits)}: {line.strip()[:100]}")
if failures:
    print(f"English copy check failed: {len(failures)} finding(s)")
    for finding in failures[:40]:
        print(f"  {finding}")
    sys.exit(1)
print(f"English copy check: {len([f for f in FILES if (ROOT / f).exists()])} file(s) clean")
