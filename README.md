# Goodtype OPAL Redesign handoff

A first-party Goodtype content pack that declares one `link-handoff-v0` route for the OPAL Redesign browser extension (TU Dresden OPAL). It contains a manifest and one JSON declaration, with no executable code.

See [ADDON.md](ADDON.md) for what it does and [docs/RELEASE.md](docs/RELEASE.md) for building and releasing.

Goodtype validates the declaration again on install. `scripts/validate.py` mirrors those host rules to catch mistakes before a release.

Licensed under the Apache License 2.0.
