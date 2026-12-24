# Verification log

## Development preview 0.1.0.dev2

Windows, Python 3.12.3. All 38 automated tests passed locally with FFmpeg available. The checks below use a temporary archive, generated test patterns, silence and a dedicated Chrome profile. The live hosted checks are separate from the automated suite.

| Check | Result |
| --- | --- |
| Full-length local video | The desktop app imported 20 minutes of 160 × 90 synthetic video at 24 fps in about 57 seconds on the test machine, including pause and resume. After reopening the archive, every JPEG was present and all 28,800 timestamps matched the expected sequence to within 0.00001 s. This throughput does not predict HD performance. |
| Ordered offline review | Reopened the test archive and passed each batch to a local counting adapter. All 28,800 IDs arrived in exact order across 1,800 grids of 1536 × 960 pixels, 180 visual batches and 21 synthesis calls. The adapter verified image files and counts. It performed no inference. |
| Hosted image test | A silent 16-frame clip contained a red circle only in the fifth frame. A real ChatGPT-authenticated CLI turn requesting gpt-6.3-astra received one grid and correctly reported the shape, position and 0.500 s timestamp. It did not receive native audio or video. |
| Desktop handoff | A file-based draft alone failed to read a synthetic manifest. The direct option submitted the synthetic transcript and images through CLI input, verified a completed turn and obtained the saved thread ID. A separate two-turn synthetic test recalled the project label and two colors in order. A full-length hosted review or transfer was not attempted. |
| Viewer and deletion | Requested the image by archive ID, clicked the [inline picture](inline.png), saved a byte-identical JPEG and jumped to the same [viewer frame](viewer.png). Range selection covered the requested interval. Erasing the temporary archive left the original clip and separately saved image intact. |
| Browser capture | A dedicated Chrome window played a silent local test pattern. The final queue check kept running through the test interval and saved 214 delivered frames with all three colors. This measures compositor deliveries, not unique video frames or a guaranteed frame rate. No YouTube, private browser profile or live microphone was captured. |

To repeat the long offline test, start the installed development environment with Tk and FFmpeg available and run `python tools/check_episode.py`. Leave its test window visible. It generates its own temporary fixture and may take several minutes. The tool uses a local counting adapter. It never invokes a model.

## Earlier development preview 0.1.0.dev1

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
