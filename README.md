<p align="center"><img src="assets/logo.png" width="128" alt="Backseat companion"></p>

# Backseat Intelligence

**An intelligence that experiences alongside you.**

Backseat keeps a searchable record of what you choose to show it. Open a clip, inspect a scene change, and ask what happened. Come back tomorrow to find the same frame, the interpretation it prompted and the evidence for a revised theory.

Created by **Lucas Mowers** · [Development preview](docs/verification.md) · [Architecture](docs/architecture.md) · [Research](docs/research.md) · [Roadmap](docs/roadmap.md)

![The Windows companion interpreting a synthetic shape study](docs/companion.png)

## Start on your computer

Use Python 3.12 with Tk and a recent FFmpeg installation providing both `ffmpeg` and `ffprobe` on PATH. Python 3.11 is the minimum. Check Tk with `python -m tkinter`. Install from this repository using a virtual environment. No developer-operated server or paid API key is required.

**Windows PowerShell**

```powershell
git clone https://github.com/Lulu641/backseat-intelligence.git
Set-Location backseat-intelligence
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\backseat.exe
```

If you used the Windows setup above, you can double-click **Start Backseat.cmd** from this checkout on later runs.

**macOS** · Use a Tk-enabled Python distribution. Install FFmpeg and PortAudio first, for example with `brew install ffmpeg portaudio`. macOS desktop behavior still needs an on-device pass.

```sh
git clone https://github.com/Lulu641/backseat-intelligence.git
cd backseat-intelligence
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
backseat
```

### Your first experience

1. Leave the model **Off**. In **Companion**, choose **Media** and select a short, non-sensitive file you have permission to analyze. Click **Start observing** and review the source before confirming.
2. Open **Timeline**. Select a visual row to see the saved frame, timestamp and scene-change score. Search for `visual` or `audio`. Try **Add theory** to save a prediction or concept, then review it in **Memory**.
3. To get a model interpretation, configure a provider below. Select the frame and click **React**. Ask a follow-up in **Companion**. Previous sessions are excluded from ordinary questions unless you enable history or select an earlier experience.
4. Stop capture and wait for active requests to finish before exporting or deleting. **Export ZIP** includes the entire archive. **Delete selected** removes dependent memories as well. **Erase all** removes the archive contents and app-managed frames. Original media and previously exported copies stay intact.

![Timeline with the selected synthetic frame and measurements](docs/timeline.png)

## Choose a model

- **Codex** · Install the [official CLI](https://github.com/openai/codex). With capture stopped, run `codex login` and choose ChatGPT. In **Settings** select Codex. If needed, point **Codex executable** to a trusted native binary. Enable hosted text consent and click **Check connection**. The default requested model is `gpt-6.3-astra`. Account eligibility, usage limits and CLI flags vary. A real reaction verifies the turn. A status check only verifies login.
- **Ollama** · Start a trusted local server on `127.0.0.1:11434` and enter an exact installed model tag. Use a vision-capable model for images. Backseat does not pull weights. Check your server's own networking settings.
- **Off** · Capture, search, theories, revision, export and deletion operate offline. There are no simulated model replies or automatic provider substitutions.

The Codex integration is an experimental user-invoked CLI workflow. Sign-in remains in Codex. No built-in OAuth flow is provided. A request can send your question, selected observations, transcripts, measurements and recalled text to OpenAI. **Attach the selected image** is a separate switch. With images enabled, Ask includes up to six recent frames from the current session, in order. Begin a question with a saved visual ID, for example `#125 Where did the ball go?`, to end that sequence at a particular frame. React uses a single sample. Replies list the attached frame IDs. Cross-session history adds text only. Ctrl+L focuses Ask.

**Open in Codex** opens a new desktop draft after confirmation. Stop capture first. Backseat saves a local snapshot of the current session’s most recent 1,000 episodic entries filtered to replies and their available questions. With images enabled you can choose to include the last six frames. The link contains the folder path and a generic draft instruction. Review the snapshot before submitting in Codex. This is a one-time handoff. Questions from older builds were never stored. Copies in the archive’s `handoffs` folder are independent exports and survive Erase all. Delete them separately. Automatic reactions and cross-session recall are optional. Hosted consent, images, history and automatic requests reset on launch. The sidebar counts requests, including attempts, without estimating billing. First viewing asks the model to stick to available evidence. Spoiler avoidance cannot be guaranteed.

## Source boundaries

| Source | What is sampled |
| --- | --- |
| Media | A local file analyzed at one-second intervals using FFmpeg. Selected JPEGs and audio measurements are retained. |
| Window | Windows only. Bring the authorized test window to the foreground during the four-second countdown. Focus or title changes stop capture. On x64 Windows, supported browser windows use Windows Graphics Capture. Protected surfaces may be blank. There is no isolated browser-tab picker. |
| Display | An explicitly selected monitor. Everything visible on it can be captured. Use a dedicated, clean display. |
| Audio | An explicitly selected OS input, alone or alongside live visuals. Audio starts off. Windows system output requires the optional `loopback` extra on Python 3.12 and a supported device. |

For local speech transcription, provide a trusted [whisper.cpp](https://github.com/ggml-org/whisper.cpp) CLI binary and compatible model in Settings. Short chunks can lose words and live recording can have gaps. The app extracts signal levels and optional transcripts locally. The hosted adapter accepts text and selected images. It does **not** send a native video or audio stream.

**Stop before signing in, entering secrets or viewing private content.** Excluded app/title terms and private-window checks are best effort. They cannot reliably detect passwords, notifications, other windows or sensitive audio. Minimize to pause. Use the visible Stop control to end capture. A submitted model request cannot be recalled. Respect consent, recording laws, platform permissions and DRM.

## Your archive and your agents

Windows uses `%LOCALAPPDATA%\Backseat Intelligence` and macOS uses `~/Library/Application Support/Backseat Intelligence`. Set `BACKSEAT_DATA` to a private dedicated directory before launch to override. SQLite, JPEGs and exports are **unencrypted**. Avoid shared or cloud-synced folders. See [security guidance](SECURITY.md).

In Timeline choose **Copy session ID**. Configure a trusted MCP client to run the virtual environment's `backseat-mcp` executable over stdio with arguments like these.

```sh
backseat-mcp --session YOUR_COPIED_SESSION_ID
```

Use the same data directory. Tools include `search_memories` with application and layer filters, `timeline`, `experience`, `evidence` and `theories`. Only add `--allow-revisions` to enable `revise_theory`. The server does not expose raw frames or start a network listener. A connected agent can transmit the text it receives. Review the session first.

## Development

Within the activated environment run `python -m pytest -q`. FFmpeg-dependent tests skip if the tools are missing. See [verification](docs/verification.md) for the manual checks and open release gates. [Contributions](CONTRIBUTING.md) are welcome. Original code is [MIT licensed](LICENSE). [Notices](NOTICE.md) cover the logo and third-party components.
