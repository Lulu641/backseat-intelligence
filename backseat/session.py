"""One recording worker and at most one reasoning turn in flight."""
import threading
import time
import uuid
import queue
from .capture import observe
from .core import provider
from .perception import CaptureError
from .provider import ProviderError


class Session:
    def __init__(self,archive):
        self.archive=archive
        self.events=queue.SimpleQueue()
        self.running=False
        self.busy=False
        self.stopped=threading.Event()
        self.paused=threading.Event()
        self.generation=0
        self.session=""
        self.turns=0
        self.count=0

    def pause(self):
        self.paused.set()
        self.generation+=1

    def resume(self):
        self.paused.clear()

    def stop(self):
        self.stopped.set()
        self.generation+=1

    def gate(self):
        while self.paused.is_set() and not self.stopped.wait(.1):
            pass
        return not self.stopped.is_set()

    def start(self,options):
        if self.running or self.busy:
            raise ValueError("Wait for current work to finish.")
        self.session=uuid.uuid4().hex
        self.stopped.clear()
        self.paused.clear()
        self.running=True
        self.count=0
        self.config=options.copy()
        threading.Thread(target=self._read,daemon=True).start()

    def _read(self):
        def active():
            return self.gate()
        try:
            for item in observe(self.config,self.archive.frames,active):
                self.events.put(("sample",(self.generation,item)))
                # Bound the number of decoded frames pending a UI decision.
                while self.events.qsize()>3 and not self.stopped.wait(.05):
                    pass
        except CaptureError as exc:
            self.events.put(("notice",str(exc)))
        except Exception as exc:
            self.events.put(("notice","Capture stopped · "+type(exc).__name__))
        finally:self.events.put(("end",None))

    def react(self,options,question="",key=None,scope=None):
        if self.busy:raise ValueError("A model request is running.")
        backend=provider(options)
        row=self.archive.store.get(key) if key else None
        if row:
            scope=row["session_id"]
        context=self.archive.recall(question,scope)
        if not row:
            if not context:raise ValueError("Observe a source or select a memory first.")
            row=context[0]
        context=[x for x in context if x["id"]!=row["id"]]
        if not self.archive.frame(row):row.pop("image_path",None)
        if question:row["text"]=row["text"]+"\nQuestion: "+question
        ids=[row["id"]]+[x["id"] for x in context]
        generation=self.generation
        self.busy=True
        self.turns+=1
        def run():
            try:
                text=backend.react(row,context,options["first"])
                self.events.put(("answer",(generation,text,ids,row["session_id"],options["model"])))
            except ProviderError as exc:self.events.put(("notice",str(exc)))
            except Exception as exc:self.events.put(("notice","Model error · "+type(exc).__name__))
            finally:self.events.put(("idle",None))
        threading.Thread(target=run,daemon=True).start()

