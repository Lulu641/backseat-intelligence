# Security and privacy

Use GitHub private vulnerability reporting on this repository if available. Otherwise open a minimal issue requesting a private channel. Do not post personal media, database exports, tokens, CLI logs, working exploits or sensitive reproduction details publicly.

## Exports and model history

Ordinary reactions request ephemeral CLI execution. **Send directly to Codex** explicitly creates a persistent conversation using supplied text and image attachments. Both the selected transcript and the requested frames may be sensitive. The folder and ZIP in `handoffs` are independent copies. A file-based draft includes an absolute path. Archive deletion cannot revoke external access, remove Codex history or erase exported files. Clear those copies separately.

## Trust boundaries

- Capture only material you are authorized to process. Use a dedicated window or clean display. Disable notifications. Stop before opening private windows, sign-ins, password managers or protected content. Foreground title and application checks can miss sensitive content between samples and elsewhere on a monitor. They cannot inspect spoken secrets. A live input may include bystanders or other apps.
- A red indicator and live Stop control accompany capture. Minimize pauses. A hidden or obscured window, another desktop or exclusive fullscreen can obscure the indicator. Never rely on visibility alone. Stop before leaving. An in-flight sample may finish and be discarded. A remote request already submitted cannot be withdrawn.
- Prefer trusted, patched local binaries and media. A file can contain unexpected streams or reference local resources. Protocol filtering is only a guard. The desktop app and optional tools run with your OS permissions. Never grant elevated permissions to observe protected windows.
- Backseat stores settings, local file basenames, application identifiers, measurements, selected images, optional transcripts and derived text. Use OS permissions and disk encryption. Keep the dedicated archive out of synced folders. The app does not store login tokens. Use the official CLI's supported credential storage and sign in separately with capture off.
- Temporary image copies for opted-in Codex turns and WAV segments for whisper.cpp use temporary directories. Normal completion removes them. Abrupt termination can leave temporary data behind. External tools may keep logs under their own policies.
- Hosted opt-in can send sensitive evidence to OpenAI, including earlier context. Redaction is heuristic. Treat selected evidence, prompts and model output as untrusted. Disabled tools and read-only execution reduce risk without providing complete isolation. A loopback server can forward data elsewhere. Use a trusted installation.
- An MCP client can share returned text onward. Only connect trusted clients. The session filter is enforced by the tools and provides no OS-level access control against local processes. Review manually written theories for private information. Revision access changes the local record.
- Deletion removes SQLite entries and dependent memories, compacts the database and removes unreferenced managed JPEGs. This cannot guarantee physical erasure on SSDs or remove backups, exports, clipboard contents, upstream copies or third-party logs. Close other archive clients before erasure. Delete exports separately.
