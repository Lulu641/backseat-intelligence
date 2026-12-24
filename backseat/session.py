"""One recording worker and at most one reasoning turn in flight."""

import queue
import threading
import uuid
import time

from .capture import observe
from .core import provider
from .perception import CaptureError
from .provider import ProviderError
from .sequence import review


class FrameSequence:
    """Resolve only the active batch, with the session scope checked on each read."""

    def __init__(self, archive, selection):
        self.archive = archive
        self.refs = [
            (n, session, i)
            for n, (session, keys) in enumerate(selection, 1)
            for i in keys
        ]

    def __len__(self):
        return len(self.refs)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        episode, session, key = self.refs[index]
        r = self.archive.store.get(key)
        if not r or r["session_id"] != session or not self.archive.frame(r):
            raise ProviderError(f"Frame #{key} unavailable. Review stopped.")
        return dict(r, _episode=episode)


class Session:
    def __init__(self, archive):
        self.archive = archive
        self.events = queue.SimpleQueue()
        self.running = False
        self.busy = False
        self.stopped = threading.Event()
        self.paused = threading.Event()
        self.generation = 0
        self.session = ""
        self.turns = 0
        self.question = ""
        self.review_series = ""
        self.frame_ids = []
        self.count = 0

    def pause(self):
        self.paused.set()
        self.generation += 1

    def resume(self):
        self.paused.clear()

    def stop(self):
        self.stopped.set()
        self.generation += 1

    def gate(self):
        while self.paused.is_set() and not self.stopped.wait(0.1):
            pass
        return not self.stopped.is_set()

    def start(self, options):
        if self.running or self.busy:
            raise ValueError("Wait for current work to finish.")
        self.session = uuid.uuid4().hex
        self.stopped.clear()
        self.paused.clear()
        self.started_at = time.monotonic()
        self.running = True
        self.count = 0
        self.config = options.copy()
        self.config["_live_ok"] = lambda: (
            not (self.paused.is_set() or self.stopped.is_set())
        )
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        def active():
            return self.gate()

        try:
            stream = iter(observe(self.config, self.archive.frames, active))
            while active():
                generation = self.generation
                item = next(stream, None)
                if item and self.config.get("series"):
                    item["series"] = self.config["series"]
                if item and self.config.get("episode"):
                    item["episode"] = self.config["episode"]
                if item is None:
                    break
                self.events.put(("sample", (generation, item)))
                # Bound the number of decoded frames pending a UI decision.
                while self.events.qsize() > 24 and not self.stopped.wait(0.01):
                    pass
        except CaptureError as exc:
            self.events.put(("notice", str(exc)))
        except Exception as exc:
            self.events.put(("notice", "Capture stopped · " + type(exc).__name__))
        finally:
            self.events.put(("end", None))

    def react(self, options, question="", key=None, scope=None):
        if self.busy:
            raise ValueError("A model request is running.")
        backend = provider(options)
        row = self.archive.store.get(key) if key else None
        if key and not row:
            raise ValueError("That observation is no longer available.")
        if row:
            scope = row["session_id"]
        focus = row["session_id"] if row else self.session or scope
        if question and focus and scope is not None:
            scope = focus
        context = self.archive.recall(question, scope)
        self.review_series = options.get("series_context", "")
        if options.get("notes_only"):
            notes = self.archive.store.series_notes(self.review_series)
            if not notes:
                raise ValueError(
                    "No prior reviews found for this series. Review an episode first."
                )
            context = notes
            row = notes[-1]
            focus = None
        if not row and focus:
            latest = self.archive.store.timeline(1, session_id=focus)
            if latest:
                row = latest[0]
        if not row:
            if not context:
                raise ValueError("Observe a source or select a memory first.")
            row = context[0]
        context = [x for x in context if x["id"] != row["id"]]
        self.question = question[:1200]
        selection = []
        if options.get("images") and focus:
            selection = options.get("selection") or [
                (focus, self.archive.store.visual_ids(focus, key))
            ]
            if not question:
                selection = [(focus, selection[0][1][-1:])]
        self.frame_ids = [i for _, keys in selection for i in keys]
        row.pop("image_path", None)
        # Place the recent dialogue ahead of keyword hits, including short follow-ups.
        if question and focus:
            dialogue = [
                x
                for x in self.archive.store.timeline(
                    12, layer="episodic", session_id=focus
                )
                if x["kind"] == "reflection" and x["id"] != row["id"]
            ][:3]
            context = list(
                {
                    x["id"]: x for x in dialogue + context if x["kind"] != "context"
                }.values()
            )[:10]
        if options.get("series_context"):
            notes = self.archive.store.series_notes(options["series_context"], key)
            context = list(
                {
                    x["id"]: x for x in [*notes, *context] if x["id"] != row["id"]
                }.values()
            )[:10]
        if key:
            # No future observations or answers in an earlier scene review.
            context = [x for x in context if x["id"] < key]
        if question:
            row["_question"] = self.question
        ids = list(
            dict.fromkeys([row["id"], *self.frame_ids, *(x["id"] for x in context)])
        )
        # Never fold a multi-session answer back into a narrower source session.
        destination = row["session_id"]
        if any(x["session_id"] != destination for x in context) or any(
            k != destination for k, _ in selection
        ):
            destination = uuid.uuid4().hex
        generation = self.generation
        self.busy = True
        self.turns += 1

        def run():
            try:
                frames = FrameSequence(self.archive, selection)
                if frames and len(frames) <= 10:
                    row["_frames"] = frames[:]
                    row["image_path"] = row["_frames"][-1]["image_path"]

                def checkpoint(group, text):
                    self.events.put(
                        (
                            "chapter",
                            (
                                generation,
                                destination,
                                [r["id"] for r in group],
                                text,
                                options["model"],
                            ),
                        )
                    )

                def progress(n, total):
                    if n > 1:
                        self.turns += 1
                    if total > 1:
                        self.events.put(
                            (
                                "notice",
                                f"Reviewing {len(frames)} frames · request {n} of {total}",
                            )
                        )

                text = review(
                    backend,
                    row,
                    context,
                    options["first"],
                    frames,
                    lambda: self.generation == generation,
                    progress,
                    checkpoint,
                )
                self.events.put(
                    (
                        "answer",
                        (generation, text, ids, destination, options["model"]),
                    )
                )
            except ProviderError as exc:
                self.events.put(("notice", str(exc)))
            except Exception as exc:
                self.events.put(("notice", "Model error · " + type(exc).__name__))
            finally:
                self.events.put(("idle", None))

        threading.Thread(target=run, daemon=True).start()
