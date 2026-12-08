# Local BGM Library (`assets/audio_library/bgm/`)

Place royalty-free / CC0 / commercially licensed `.mp3` or `.wav` background music tracks here and register each track in `assets/audio_library/manifest.json` with:
- `id`: unique track id
- `path`: `bgm/<filename>`
- `moods`: subset of `["calm", "focused", "energetic", "cinematic", "tense"]`
- `license`: e.g. `CC0-1.0` / `ROYALTY_FREE_LOCAL` / `OWNED-BY-OPERATOR`
- `author`: creator or library name
- `rights_state`: `"CLEARED_LOCAL"`
- `sha256`: lowercase SHA-256 hex digest of the file

> **Policy**: STRICT production runs NEVER fall back to Python sine-wave BGM. When no cleared track exists here, production prints an operator reminder and proceeds cleanly with voice + layered SFX only.
