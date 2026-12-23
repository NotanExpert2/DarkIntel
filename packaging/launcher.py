"""Launch the installed desktop or use --cli for command-line reviews."""
import sys
from pathlib import Path

if __name__ == "__main__":
    if getattr(sys, "frozen", False) and Path(sys.executable).stem.lower() == "darkintelcli":
        from darkintel.cli import main
        sys.exit(main())
    if sys.argv[1:2] == ["--cli"]:
        from darkintel.cli import main
        sys.exit(main(sys.argv[2:]))
    from darkintel.desktop import main
    sys.exit(main())
