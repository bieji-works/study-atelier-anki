# Study Atelier Privacy & Data Behavior

Study Atelier is a local-first Anki Desktop add-on by **bieji-works** with optional user-initiated cloud integrations.

## Local-First Storage

- All settings, study plans, habits, On This Day caches, browser shortcuts/cookies, mind maps, roadmaps, notebooks, and imported music files are stored locally under your active Anki profile directory (`SynapsePro_Data/`).
- Optional credentials (Flomo MCP token or OpenAI-compatible API key) are stored separately in local files inside `SynapsePro_Data/` with restricted (`0600`) permissions on POSIX systems and are never synced in `addon_settings.json`.
- Gamification progress, deadlines, music state, and non-secret preferences live in Anki collection config or local profile data.
- Study Atelier includes no onboarding telemetry and never contacts external analytics servers.

## Optional Online Features (User-Initiated Only)

- **On This Day · Flomo MCP:** connects directly to `https://flomoapp.com/mcp` only when you configure a personal Flomo MCP token.
- **On This Day · AI Digest (Optional):** sends your compact On This Day summary prompt to your configured OpenAI-compatible endpoint only when explicitly enabled.
- **Website Sidebar & Focus Music:** loads websites or SoundCloud streams chosen by you. No browsing data is proxied or collected by the add-on author.
- **Live Audio Bass Monitor (macOS):** analyzes system output loudness locally in-memory to animate visuals; zero audio is recorded or transmitted.

## Support & Issues

Questions, feedback, or bug reports can be submitted at <https://github.com/bieji-works/study-atelier-anki/issues>.
