# Changelog

All notable public changes to GameAgents are documented here.

## [Unreleased]

- Moved the shared web and desktop toolchain to `modules/game`. Use `code/game.py`. The old CLI still forwards saved commands.
- All six engine templates now initialize empty projects. Lifecycle tests on a scaffold cannot authorize greybox approval or packaging.

## [0.1.0] - 2026-12-29

First version, based on VideoAgents 1.0.52.

### Added
- **Web game projects.** The new-project wizard asks for an idea or a novel, the engine (Canvas 2D, Phaser 3 or Three.js), scope, platform, orientation and language.
- **Game development workflow.** Fourteen phases from project setup to release, with six sign-off points and tasks that depend on the scope and the systems a game uses.
- **Web game toolchain.** `code/webgame.py` creates a playable skeleton and checks, builds, tests in Chromium and packages the game.
- **Play, Game design, and Art & audio pages.**
- **Game style library.** 37 game art styles in four families, each with a prompt in 12 languages, an original cover and reference games.
- **Local game software.** `code/gametool.py` and Settings → Game tools work with installed copies of Blender, Unreal Engine, Unity and Godot. Unity and Godot have not been run against a real editor yet.

### Changed
- GameAgents accounts sign in only at https://gameagents.cc/account/.
- New theme colour.

### Removed
- Film, demo-video, audio-to-video, digital-human and 3D Motion project types and their pages.
