"""Entry point of the installed program: starts the local web page on 127.0.0.1 and opens the browser.
Closing this window stops the program."""
import sys

from pcx.__main__ import main

if __name__ == "__main__":
    sys.exit(main(["serve"]))
