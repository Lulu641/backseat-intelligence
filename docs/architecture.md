# Architecture

```mermaid
flowchart LR
  UI[Desktop and consent] --> S[Session worker]
  S --> P[Perception]
  P -->|sample events| UI
  UI --> A[Archive]
  A --> D[(SQLite and selected JPEGs)]
  A -->|bounded recall| R[Reasoning and revision]
  R -->|permitted inputs| B[Codex CLI or Ollama]
  B -->|interpretation| UI
  M[Scoped stdio MCP] --> D
```

1. **Perception** · `capture.py` coordinates device selection and foreground checks. `perception.py` compares 48 × 27 RGB thumbnails at most once per second by default. A normalized difference of 0.12 or a ten-second checkpoint selects a frame. A local file is decoded on its own clock, independent of wall time. Offsets pair video samples with audio segments. Audio analysis reports RMS, peak and a coarse energy band. These measurements cannot identify speech or sound events by meaning.
2. **AI integration** · `provider.py` implements status and reaction operations. Each model sees bounded fields and ordered frames via direct attachments or numbered contact sheets, or one sample per reaction. Hosted processing requires explicit consent. Native audiovisual input is disabled. The app never reads authentication files. The local adapter requires an installed model on loopback and rejects redirects, proxies and identified cloud tags. The local server must itself be trustworthy.
3. **Memory** · `memory.py` stores sensory observations, working summaries, episodic reflections and semantic theories. Each record has an ID, session, UTC time, source, confidence and evidence. Source offsets are distinct from ingestion timestamps. Confidence is an assigned heuristic, never a calibrated probability. Foreign keys connect evidence and revisions. `core.py` owns the JPEG directory, ZIP export and cascading deletion.
4. **Reasoning** · `session.py` builds each turn from a focal row plus local matches. Up to four terms contribute candidates, recent entries fill gaps, and recall returns at most ten rows. Selecting a row explicitly restricts retrieval to that session. Cross-session questions require a separate switch. Mixed answers receive a separate session ID. Reflections and short working summaries link to the supplied records. People can record hypotheses and revise them against further evidence. No autonomous belief updater runs while the app is closed.
5. **Desktop** · `app.py` uses Tk. The UI owns database writes and rendering. A capture worker emits samples through a queue with backpressure. One model turn runs at a time. Pause and stop invalidate pending results. In-flight operations may finish before the worker exits. Automatic requests are spaced by at least 15 seconds during an observation and require the same settings that were confirmed at start.
6. **Agent connectivity** · `agent.py` implements local MCP over standard input/output. It filters reads by session, returns selected measurements instead of files, and verifies support IDs before an explicitly enabled theory revision. Session selection is a tool boundary. Anyone with independent access to the OS account can read the local files.

## Operational limits

The adaptive media reader seeks once per interval for each stream. Full video mode decodes sequentially with PyAV. Review loads one batch at a time. The UI writes observations in short SQLite transactions. The live Windows queue stops on overload and reports the problem. Very long or interframe-compressed videos can be slow. Live audio runs in serial chunks and can have gaps, especially with transcription. Track offsets enable approximate alignment. Hardware timestamps and gapless synchronization remain future work. A capture stopped by a privacy check requires a fresh start. The app does not attempt protected-media workarounds.
