"""Command-line entry point: python caravan_cli.py <command> [--data DIR]."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from caravan import cli, io_utf8  # noqa: E402

if __name__ == "__main__":
    io_utf8.setup_stdout()
    sys.exit(cli.main(sys.argv[1:]))
