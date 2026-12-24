"""Only the private, fictional, read-only viewer entry point is exposed."""
import argparse
import getpass
import os
import secrets
import sys
import warnings

from monstera.research_viewer import ResearchClient, ResearchViewer, serve_viewer


def main():
    parser = argparse.ArgumentParser(description="Monstera fictional research viewer")
    parser.add_argument("--origin", default="http://127.0.0.1:8786")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        # Validate imports, loopback restrictions and server construction without
        # connecting to a remote endpoint, reading data or asking for a token.
        client = ResearchClient("http://127.0.0.1:8786", secrets.token_urlsafe(40))
        with ResearchViewer(client, 0):
            print("Monstera fictional viewer self-test OK")
        return
    if not os.environ.get("MONSTERA_VIEW_TOKEN"):
        # Never pass the token as a command argument or save it to disk.
        if not sys.stdin.isatty():
            parser.error("private viewer token requires an interactive terminal or process environment")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            os.environ["MONSTERA_VIEW_TOKEN"] = getpass.getpass("Private viewer token: ")
    serve_viewer(args.origin, args.port, args.open)


if __name__ == "__main__":
    main()
