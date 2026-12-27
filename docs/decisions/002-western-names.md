# 002 · Western names: only the Western one, duplicates merged

Date: 2026-12-27 · Status: accepted

## Context
Many games are listed under their Japanese name ("Rockman 3"), and part of them are also listed under the Western one.
Nothing in the data folder links the two names of an NES game.

## Decision
A listed game shows only its Western name, is found by both names, and on NES merges with the Western copy already listed.
When both names do not fit in the 72 characters of a search key, the Japanese one is cut at a whole word.
The list is a file in the data folder, keyed by DB id: MAME `hash/nes.xml` (CC0-1.0, `cloneof` links) plus rows approved by hand.
Five games keep their name and stay visible beside the Western one: Donald Duck, Mickey Mouse III - Yume Fuusen,
Obake no Q Tarou - Wanwan Panic, Gegege no Kitarou - Youkai Daimakyou and Pro Yakyuu - Family Stadium.

## Why
- One entry per game under the name the owner knows.
- The five have other characters in their Western version, so the owner does not count them as the same game.
- Hiding is reversible: only the catalog changes, no ROM is deleted.

## Alternatives considered
- Matching names at run time: a wrong match renames or hides a game without anyone seeing it.
- Showing both names: the list row is too narrow for two titles.
- Keeping both copies: the same game listed twice.
