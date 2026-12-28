# 001 · Console interface: the factory menu, redesigned

Date: 2026-12-26 · Status: accepted

## Context
The console (Pandora Games 21S, AUSTAR-L01) needed a nicer, easier interface. Two paths were prototyped and compared: A, redesign the factory menu; B, replace the system with Batocera.

## Decision
Path A: keep the factory firmware and change its database, config files and theme. Batocera is dropped, and so is its feasibility test.

## Why
The owner chose it after comparing both prototypes. What the research showed about path B:
- Nothing found shows Batocera, or any other system, booting on the AUSTAR-L01. Whether the board boots a foreign card, its RAM size and its stick wiring are unknown.
- Path A needs no new system: the factory menu keeps its positions, fonts and video box in JSON files of the theme.

## Alternatives considered
- Batocera: unproven on this board. Its repo has an H3 target, but none of its board folders matches the card's `orangepi-plus`, and no official image was confirmed.
- A third-party H3 fork with releases (`Yumi-Lab/Batocera-SmartPiOne`): built for another board.

## Notes
- Update, 2026-12-27: the console does boot another system from the microSD. Batocera 44 for the Orange Pi One reached its menu,
  after a 10-minute wait on its logo and one restart. The decision stays: the factory menu does the job. The simulation of
  the Batocera screens was removed from the repo.
