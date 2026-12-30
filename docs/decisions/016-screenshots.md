# 016 · Added games get a libretro screenshot as their video

Date: 2026-12-30 · Status: accepted

## Context
An added game has no video, and the console shows an empty preview for it. The factory videos are short 304x224 clips.

## Decision
After an add, `shots.py` downloads one in-game screenshot from thumbnails.libretro.com and turns it with `ffmpeg` into a
one-frame `movies-propias/<name on the card>.avi` (mpeg4 FMP4 304x224), the format seen playing on the console.

## Rules
- `ffmpeg` and internet are optional: without them, or with no match, the game is added and shown as "sin imagen".
- The list of a system is matched on this computer; only the chosen file name is requested.
- A file that the server answers 404 for is asked to `raw.githubusercontent.com/libretro-thumbnails/<system>`: the server
  lacks some that the repository has. A git symlink there is not followed, as that would ask for a name sent by the server.
- Downloads are not trusted: https, same host, size and time limits, PNG signature and size, `ffmpeg` reads only that file.
- An existing video is never replaced by the automatic search.
- Two games with one name on the card share the video, so neither gets one. Hidden catalog rows do not count.
- A removal deletes only a video with the `pandora-shot` comment. Nothing is deleted from the card.
- The image is stretched to 304x224.

## Why
- `build.py` and `card.py` already take `movies-propias/` (015), so nothing changes on the way to the card.
- A screenshot is not worth failing an add for.

## Alternatives considered
- Real gameplay video: large downloads and no free source for all three systems.
- Sending the game name to a search service: it gives away what the owner types.

## Notes
- A card write started while an image is being searched packs no image for that game: the next write does.
- A screenshot made here has not been seen on the console yet.
