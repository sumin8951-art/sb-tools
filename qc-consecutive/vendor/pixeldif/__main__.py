"""python -m pixeldif — see pixeldif/__init__.py (upstream has no __main__; added for vendoring)."""
import sys

from . import main

if __name__ == "__main__":
    sys.exit(main())
