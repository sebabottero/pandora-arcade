# 015 · Own videos come from `movies-propias/` in the data folder

Date: 2026-12-30 · Status: accepted

## Context
Some factory games have no video, and an added game never has one. The console plays `movies/<game>.avi`.

## Decision
`build.py` copies `movies-propias/<name on the card>.avi` into `movies/` of the package. `card.py write --build` passes the same
folder, so the video is saved, compared and undone as any other file of the package.

## Rules
- Names are compared without letter case, after an added game gets its name without spaces.
- A file that matches no listed game, or lacks the `RIFF....AVI ` header, is left out and named. It does not stop the build.
- Files starting with `._` are ignored.
- Nothing deletes a video from the card. To go back, write the old one.

## Why
- The name is the only link the console has between a game and its video, so no list is needed.
- A video is not worth stopping a write for.

## Alternatives considered
- Converting any video: it needs ffmpeg on every build.
- Deleting the video that left the folder: `card.py` never deletes on a write.

## Notes
- No own video has played on the console yet.
