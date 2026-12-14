# Building and releasing

Use Python 3.12 or newer.

```sh
python scripts/validate.py
python -m unittest discover -s scripts
python scripts/package.py
```

Packaging uses the manifest inventory, a fixed ZIP timestamp and a stable entry order. The ZIP and SHA256SUMS are under `target/package/`. The runtime package contains only the manifest and the handoff declaration.

## Signing

`release-public-key.pem` is this pack's Ed25519 release public key. The matching private PEM is the `ADDON_SIGNING_KEY` Actions secret. Goodtype's catalog entry for `opal-handoff` carries the same public key; rotating it requires a Goodtype release.

A `v<manifest version>` tag on a commit reachable from `main` triggers Windows validation and packaging. The publisher signs the descriptor containing the ZIP filename, size and SHA-256, verifies the 64-byte signature against the checked-in public key, then publishes the ZIP, checksum, `content-update.json` and `content-update.json.sig`.

## Host version

The manifest requires `link-handoff-v0` and, because the declaration has `followers`, `handoff-followers-v0`. The registry's `feature-versions.json` maps each feature to the first Goodtype version that can install this pack, so older Goodtype versions are never offered it.
