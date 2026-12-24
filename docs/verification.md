# Verification log

Development preview 0.1.0.dev1. These results describe a Windows run with Python 3.12.3. The automated suite uses temporary data, generated test patterns, silence and provider doubles. It never requires an account or reads a real microphone.

| Check | Result and reproduction |
| --- | --- |
| Automated suite | 27 tests passed with FFmpeg and ffprobe available. Run `python -m pytest -q` from the installed checkout. The suite exercises sampling, memory links, scoped retrieval, privacy guards, provider contracts, media sync, export, cleanup and stdio MCP. |
| Installed entry point | Launched the Windows GUI script with an isolated data directory. Verified the Backseat Intelligence window and new database, then closed the test process normally. |
| Desktop media | A generated four-second clip showed a white circle on blue for two seconds and a white triangle on red for two seconds, with silent mono audio. The UI recorded visual offsets 0 and 2 and audio offsets 0, 1, 2 and 3. See the [timeline](timeline.png). |
| Actual hosted reaction | With explicit text and image permissions, selecting the second frame and using React through the desktop app produced the [pictured interpretation](companion.png). The requested model was gpt-6.3-astra. Audio evidence was computed locally. This was a separate live CLI test. |
| Persistence | Reopened the synthetic archive after closing the UI. Six observations and two derived entries survived. Deletion removed retained frames. |
| Window and controls | Used only a dedicated synthetic window, with a test guard limiting the grab to its exact handle. Declining start kept observation off. An accepted run displayed the Stop badge and sampled one blue card. Minimizing paused capture and hid the badge. Stop ended the worker. A separate foreground-loss test rejected further capture. |
| Browser playback | A local silent MP4 played in a dedicated Chrome window. The old window grab yielded a single black frame. Windows Graphics Capture sampled blue, green, red, blue and green in order from the looping clip. This test excludes YouTube, audio output and protected surfaces. |
| Agent isolation | Started a real MCP subprocess, initialized a client, searched and retrieved one permitted session and verified another session's ID was refused. Revision tools were absent by default. |

## Before tagging 0.1.0

- Repeat the desktop checks on macOS with OS permissions both granted and denied. Test the Windows display path on an isolated display. No full personal desktop was sampled.
- Route a consented, non-sensitive fixture through an isolated audio input and Windows loopback. Verify levels, alignment, overflow behavior and removal of temporary Whisper files after success and failure. Device enumeration alone is insufficient.
- Run a real offline vision turn with a supported local model. The tested machine had no available local Ollama service. Exercise invalid and revoked authentication without observing sign-in.
- Inspect built artifacts and clean installation on both operating systems. Check foreground transitions, pause and stop during long jobs, retained data and model request limits again.

Never submit private screenshots, logs, account tokens or exported archives as evidence. These screenshots contain only the application and a synthetic example.
