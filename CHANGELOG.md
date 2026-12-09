# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed
- Positioning: free-first, not free-only. Paid APIs are documented as an explicit
  opt-in and never an automatic fallback; the switch itself is on the roadmap.
- Discoverability: repository description, topics and README keywords.

### Added
- Language switch: English by default, Polish optional.
- Command center with live host snapshot, queue, usage and latency.
- Android client: single-line composer, streaming replies, voice mode.

### Fixed
- Host snapshot endpoint missing on older host builds, which made the command
  center show "Offline".

## [0.1.12] - 2026-12-09

### Added
- Android client release with pairing, chat, tasks and settings.
- English and Polish interface.

## [0.1.0] - 2026-11

### Added
- Initial zero-cost gateway: policy engine, routing, failover, quota ledger.
- FastAPI backend, PostgreSQL schema, nginx front end.
- Static admin dashboard.
- Android/Termux host scripts.
- Installable PWA assistant.
