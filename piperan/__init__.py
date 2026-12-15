"""Motor de análise de flexibilidade (B31.3, como o CAESAR II).

As matrizes do modelo são pequenas (centenas a poucos milhares de graus de liberdade): com o OpenBLAS em todos os
núcleos, as threads brigam entre si e o solve fica ~200× mais lento (caso A: 2,3 s → 11 ms por solve com 1 thread).
Por isso 1 thread — antes de qualquer `import numpy`."""
import os

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
