#!/usr/bin/env python3
"""The password dialog of sudo -A for the card buttons of page.py. osascript takes this process over and writes the answer
to sudo: the page and its server never see the password. macOS only."""
import os

SCRIPT = """activate
set answer to display dialog "La página necesita la contraseña de tu Mac para abrir la tarjeta de la consola." default answer "" with title "Mi consola" with hidden answer giving up after 120
if gave up of answer then error number -128
text returned of answer"""


def main():
    os.execv('/usr/bin/osascript', ['osascript', '-e', SCRIPT])


if __name__ == '__main__':
    main()
