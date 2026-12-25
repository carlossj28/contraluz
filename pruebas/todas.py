"""Pasa todas las pruebas a la vez, cada archivo en su proceso. Uso: .venv/bin/python pruebas/todas.py"""
import subprocess
import sys
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
start=time.time()
jobs={f.stem:subprocess.Popen([sys.executable,"-W","ignore",str(f)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
      for f in sorted(HERE.glob("test_*.py"))}
failed=0
for name,job in jobs.items():
    output=job.communicate()[0]
    lines=output.strip().splitlines() or ["sin salida"]
    print(f"{'bien ' if job.returncode==0 else 'FALLA'} {name} · {next((l for l in reversed(lines) if l.startswith('Ran')),lines[-1])} · {lines[-1]}")
    if job.returncode:
        failed+=1
        print(output)
print(f"{len(jobs)-failed} de {len(jobs)} archivos bien en {time.time()-start:.0f} s")
sys.exit(bool(failed))
