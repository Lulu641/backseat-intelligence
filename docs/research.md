# Research notes and decisions

Backseat asks a narrow research question. Can an assistant use an earlier observation to improve an answer later, while showing which evidence changed its view? The first implementation keeps the archive independent of the reasoning provider. It can collect and inspect evidence even when the model is unavailable.

## OpenAI authentication and transport

| Surface | Finding | Consequence |
| --- | --- | --- |
| [Sign in with ChatGPT DevKit](https://github.com/openai/sign-in-with-chatgpt-devkit) and [cookbook](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt) | The development kit demonstrates subscription-backed sign-in with local and UI examples. Eligibility and distribution requirements depend on the preview. | For a native sign-in flow, verify app eligibility and registration, use the documented authorization grant and platform credential store, and handle cancellation and revocation. Backseat currently delegates login to Codex. |
| [Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform) and [Codex source](https://github.com/openai/codex) | The CLI, SDK and App Server offer different levels of control over the agent harness. A persistent server can stream turn events. The SDK adds a client runtime. | A short-lived child process keeps this Python preview simple and gives each turn an explicit context boundary. Startup overhead and version-sensitive flags are real costs. |
| [App Server](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server) | The token-sharing integration requires a properly authorized host application. A local stdio client performs initialize/initialized, starts a thread and turn, then tracks output and completion events. | This is the candidate for cancellable streaming once eligible. The app must own the authorized credential lifecycle. Reusing another client's private token file would violate that boundary. |
| [Preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations) | The preview supports text and supported image/file inputs subject to model capabilities. Native audio, video and transcription are unavailable there. HTTP callers must manage context and supported fields, including storage restrictions. | Pass a selected image and bounded text. Keep audio decoding, analysis and transcription local. Never infer that model branding unlocks other transports. |
| [Astra overview](https://learn.chatgpt.com/docs/whats-new/gpt-63-astra) | Product-level multimodal capabilities vary across interfaces. | Treat the configured model ID as a request. Verify with an actual image turn on the chosen interface. |
| [CLI authentication](https://learn.chatgpt.com/docs/auth) and [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) | A user can log in to the official CLI and run a non-interactive turn with structured output. Login status alone cannot establish inference. | Check for ChatGPT authentication, exclude API-key environment variables, require a successful exit and completed response, and surface failures. |

**What worked on Windows.** Codex CLI 0.180.0-alpha.5.1 reported a ChatGPT login. A real turn requesting `gpt-6.3-astra` recognized a synthetic blue circle. A second run through the desktop timeline identified a white triangle on red and referred to the supplied silent-track measurements. These probes confirm image and text behavior through this CLI on this account. They do not independently attest the backend checkpoint. The tested CLI offered image input and text on stdin. No native audio/video path was established. The optional local Ollama service was unavailable.

The CLI adapter is experimental, for individual user-directed use subject to account terms and limits. It runs an ephemeral read-only turn in a temporary directory with user config ignored and specific tools disabled. There is no embedded OAuth client, credential export, shared account, API key fallback or developer proxy. A command-line sandbox and prompt instructions provide limited defense against untrusted content. Review the installed CLI, policies and permissions before connecting.

## Comparable systems

[Screenpipe](https://github.com/screenpipe/screenpipe), its [memory overview](https://docs.screenpipe.com/ai-memory) and [ChatGPT integration](https://docs.screenpipe.com/chatgpt) illustrate timestamped local screen and audio evidence, application-aware accessibility and OCR, searchable SQLite history, provider integration and agent access. The project describes commercial licensing restrictions. This implementation was written independently and incorporates no Screenpipe code. Verify upstream licensing before considering any reuse.

This preview deliberately narrows capture to explicit sessions. It uses a Windows window handle or a selected monitor, foreground checks on Windows and macOS, short audio buffers and adaptive pixel comparisons. Application and session indexes support targeted retrieval. Literal substring search still scans candidates. MCP uses stdio with one session selected at launch. There is no always-on local HTTP service, OCR index or scheduled background agent.

## Memory and reasoning

[Generative Agents](https://arxiv.org/abs/2304.03442) describes a stream of observations, retrieval by relevance, recency and importance, and reflection that informs planning. Here an observation is immutable evidence. Interpretations point to evidence IDs and revisions supersede prior beliefs. The current retriever combines term matches with recent rows. Importance scoring, autonomous planning and calibrated predictions remain experiments.

[MemGPT](https://arxiv.org/abs/2310.08560) treats context as a scarce working resource backed by external memory. SQLite persists history while each request gets selected evidence and a bounded working set. The application owns this policy. The model cannot page through the database on its own. Test the tradeoff by comparing recent-only, retrieved and retrieved-plus-reflection contexts on the same predeclared questions.

See the [evaluation plan](roadmap.md) for the proposed experiment and [verification log](verification.md) for what has actually run.
