<p align="center"><img src="assets/logo.png" width="128" alt="Backseat companion"></p>

# Backseat Intelligence

**An intelligence that experiences alongside you.**

Backseat keeps a searchable record of what you choose to show it. Open a clip, inspect a scene change, and ask what happened. Come back tomorrow to find the same frame, the interpretation it prompted and the evidence for a revised theory.

 [Development preview](docs/verification.md) · [Architecture](docs/architecture.md) · [Research](docs/research.md) · [Roadmap](docs/roadmap.md)

![A frame retrieved directly in the conversation](docs/inline.png)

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

### Watch and revisit a sequence

1. Leave the model **Off**. Select **Media** and choose a short file you have permission to analyze. Fill in **Series** and **Episode** if you want to group related videos. Each observation session is a new episode in capture order. Reuse the exact series name when adding the next one.
2. Leave **Every frame** checked for full local video decoding. Click **Start observing** and confirm the source. Allow several GB per long episode. The app keeps JPEGs up to 1280 × 720, including repeated frames. Uncheck the option to save only changes and periodic checkpoints.
3. Click **View frames** and select a saved session. Scrub, step with the arrow keys or type a position such as `371` and click **Go**. Use `#371` for an archive ID. IDs can skip numbers because audio and notes share the same database.
4. In **Companion**, type `show frame 371` to display archive image #371 without a model. Click the image to enlarge it or **Save JPEG**. Use Ctrl+L to focus the question box.
5. Mark **Set start** and **Set end** for a shorter sequence. **Ask on range** lets you pose a question. **Game study** requests observations about cues, timing and feedback plus ideas to test in an original game. The output is an interpretation, so verify claims against the frames.
6. For a model review, select a provider and enable image attachments. Click **Review** for a chronological recap. Review the scope and request estimate before sending. Stop cancels the remaining batches. A request already submitted can finish.

![Frame viewer with a one-frame event at 0.500 seconds](docs/viewer.png)

| Question scope | What Backseat uses |
| --- | --- |
| Episode | All saved images of the active session as of the request |
| Series | All sessions matching the series name in observation order, with bounded prior notes |
| Range | The inclusive interval selected in View frames |
| Latest | Up to ten most recent saved images |
| Notes | Up to six recent episode or series interpretations, text only, including after restart |

For a specific earlier moment, begin a question with a saved visual ID, for example `#125 What changed?`. That selects the episode through that ID. Use a narrow range to inspect fine detail. Timeline **React** and automatic reactions use at most one image per turn. Automatic reactions do not constitute an episode review.

### What a long review costs

Up to ten images go individually. Larger batches use numbered 4 × 4 grids of up to 16 tiles with a 384 × 216 image area per tile. A request receives up to ten grids. Partial findings are saved and the next batch receives a bounded excerpt of prior findings. The final answer combines reports in groups of up to ten. It cannot inspect the entire video at original resolution in a single context.

For 20 minutes at 24 fps, a complete review plans 28,800 frames, 1,800 grids, 180 visual requests and 21 synthesis requests. At an illustrative 10–60 seconds per call that is roughly 34 minutes to 3 hours 21 minutes plus processing. Actual speed, quota and effective cost depend on the provider. The app cannot quote remaining subscription usage. Inspect the local frames for free before choosing a scope. Prefer **Notes** or **Latest** for quick follow-ups. A new episode review processes the selection again.

## Choose a model

- **Codex** · Install the [official CLI](https://github.com/openai/codex). With capture stopped, run `codex login` and choose ChatGPT. In **Settings** select Codex. If needed, point **Codex executable** to a trusted native binary. Enable hosted text consent and click **Check connection**. The default requested model is `gpt-6.3-astra`. Account eligibility, usage limits and CLI flags vary. A real reaction verifies the turn. A status check only verifies login.
- **Ollama** · Start a trusted local server on `127.0.0.1:11434` and enter an exact installed model tag. Use a vision-capable model for images. Backseat does not pull weights. Check your server's own networking settings.
- **Off** · Capture, search, theories, revision, export and deletion operate offline. There are no simulated model replies or automatic provider substitutions.

Backseat uses an experimental CLI integration with ChatGPT login. Hosted questions can send selected images, observations, transcripts and recalled text to OpenAI. Hosted consent, image permission, history and automatic reactions reset at each launch. The sidebar counts attempts. First viewing asks the model to avoid external plot knowledge, but spoilers remain possible.

### Continue in Codex

Stop capture first. Choose **Open in Codex** and confirm whether to include images. The app creates a separate local folder and **Backseat.zip** with an ordered manifest, selected images and conversation entries. The transcript covers available questions and replies among the latest 1,000 episodic records per selected session. **Range** and **Latest** restrict images only. The conversation can include other moments in those sessions. Early versions did not retain user questions.

With Codex and the relevant sharing permissions enabled, a separate dialog shows the transfer count and asks whether to send. **Yes** sends text and images to a new persistent Codex CLI thread and opens that thread in the desktop app. Long transfers use the same image grids, with up to 24,000 characters of serialized transcript per turn. The model may compact older context. **No** requests a file-based draft instead. A draft may lack local file access. **Cancel** leaves the prepared folder and ZIP on disk. If necessary, use **ZIP folder** to attach the archive yourself after checking its contents. This is a snapshot. Later changes in either app do not sync.

## Source boundaries

| Source | What is sampled |
| --- | --- |
| Media | Local video uses PyAV for sequential decoding in Every frame mode. Adaptive mode samples with FFmpeg. Audio measurements and optional local transcripts are stored separately. |
| Window | Windows only. Bring the authorized test window to the foreground during the four-second countdown. Focus or title changes stop capture. On x64 Windows, Every frame processes the frames delivered by Windows Graphics Capture. It can miss frames, repeat frames or stop under load. Use a local file for frame-accurate access. Protected surfaces may be blank. There is no isolated browser-tab picker. |
| Display | An explicitly selected monitor. Everything visible on it can be captured. Use a dedicated, clean display. |
| Audio | An explicitly selected OS input, alone or alongside live visuals. Audio starts off. Windows system output requires the optional `loopback` extra on Python 3.12 and a supported device. |

For local speech transcription, provide a trusted [whisper.cpp](https://github.com/ggml-org/whisper.cpp) CLI binary and compatible model in Settings. Short chunks can lose words and live recording can have gaps. The app extracts signal levels and optional transcripts locally. The hosted adapter accepts text and selected images. It does **not** send a native video or audio stream.

**Stop before signing in, entering secrets or viewing private content.** Excluded app/title terms and private-window checks are best effort. They cannot reliably detect passwords, notifications, other windows or sensitive audio. Minimize to pause. Use the visible Stop control to end capture. A submitted model request cannot be recalled. Respect consent, recording laws, platform permissions and DRM.

## Your archive and your agents

**Export ZIP** in Timeline exports the whole archive. **Delete selected** also deletes dependent memories. **Erase all** removes archive records and app-managed frames. Separate exports, saved pictures, Codex threads and local handoff folders survive deletion. Remove these separately.

Windows uses `%LOCALAPPDATA%\Backseat Intelligence` and macOS uses `~/Library/Application Support/Backseat Intelligence`. Set `BACKSEAT_DATA` to a private dedicated directory before launch to override. SQLite, JPEGs and exports are **unencrypted**. Avoid shared or cloud-synced folders. See [security guidance](SECURITY.md).

In Timeline choose **Copy session ID**. Configure a trusted MCP client to run the virtual environment's `backseat-mcp` executable over stdio with arguments like these.

```sh
backseat-mcp --session YOUR_COPIED_SESSION_ID
```

Use the same data directory. Tools include `search_memories` with application and layer filters, `timeline`, `experience`, `evidence` and `theories`. Only add `--allow-revisions` to enable `revise_theory`. The server does not expose raw frames or start a network listener. A connected agent can transmit the text it receives. Review the session first.

## Development

Within the activated environment run `python -m pytest -q`. FFmpeg-dependent tests skip if the tools are missing. See [verification](docs/verification.md) for the manual checks and open release gates. [Contributions](CONTRIBUTING.md) are welcome. Original code is [MIT licensed](LICENSE). [Notices](NOTICE.md) cover the logo and third-party components.
