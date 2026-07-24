"""Garante que a raiz do projeto esteja no sys.path para os testes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
