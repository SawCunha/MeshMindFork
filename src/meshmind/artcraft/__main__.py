import sys
from pathlib import Path

from meshmind.artcraft import make

make(Path(sys.argv[1]))
