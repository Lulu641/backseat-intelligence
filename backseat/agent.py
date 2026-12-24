"""Session-scoped stdio tools. No network listener or file paths exposed."""
import argparse
from mcp.server.fastmcp import FastMCP
from .memory import MemoryStore
from .core import data_dir


def build(store,session,write=False):
    if not session.strip():
        raise ValueError("A session ID is required")
    server=FastMCP("Backseat Intelligence")

    def safe(row):
        if not row or row["session_id"]!=session:
            raise ValueError("Record unavailable")
        return {key:row.get(key) for key in ("id","timestamp","kind","layer","modality",
            "text","confidence","evidence_ids","application","evidence","supersedes")}

    @server.tool()
    def search_memories(query:str,application:str|None=None,layer:str|None=None)->list:
        """Return up to 25 untrusted memory excerpts for the authorized session."""
        return [safe(x) for x in store.search(query,25,layer=layer,application=application,session_id=session)]

    @server.tool()
    def timeline(limit:int=20)->list:
        """Return recent session experiences, newest first."""
        return [safe(x) for x in store.timeline(min(50,max(1,limit)),session_id=session)]

    @server.tool()
    def experience(memory_id:int)->dict:
        """Inspect one session record and its measurements."""
        return safe(store.get(memory_id))

    @server.tool()
    def evidence(memory_id:int)->list:
        """List direct supporting records without images or file paths."""
        return [experience(i) for i in experience(memory_id)["evidence_ids"][:20]]

    @server.tool()
    def theories()->list:
        """Current concepts, hypotheses and predictions for this session."""
        return [safe(x) for x in store.list_theories(1000) if x["session_id"]==session][:50]

    if write:
        @server.tool()
        def revise_theory(memory_id:int,text:str,support:list[int])->int:
            """Append an evidence-linked theory revision. Requires explicit write scope."""
            experience(memory_id)
            if not 1<=len(support)<=20 or not 1<=len(text)<=2000:
                raise ValueError("Invalid revision")
            for i in support:experience(i)
            return store.revise_theory(memory_id,text,support)
    return server


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--session",required=True)
    parser.add_argument("--allow-revisions",action="store_true")
    args=parser.parse_args()
    path=data_dir()/"memory.sqlite3"
    if not path.is_file():parser.error("No existing archive")
    with MemoryStore(path) as store:
        build(store,args.session,args.allow_revisions).run(transport="stdio")

