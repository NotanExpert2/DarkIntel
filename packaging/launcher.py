"""Launch the installed desktop or use --cli for command-line reviews."""
import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["--cli"]:
        from darkintel.cli import main
        sys.exit(main(sys.argv[2:]))
    from darkintel.desktop import main
    sys.exit(main())
