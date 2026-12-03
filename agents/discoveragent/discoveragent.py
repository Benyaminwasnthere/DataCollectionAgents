import asyncio
import json
import warnings
from pathlib import Path
from typing import Any

from llama_index.core.agent.workflow import FunctionAgent
from llama_index.core.tools import FunctionTool
from llama_index.llms.ollama import Ollama
from pydantic import PydanticDeprecatedSince20

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

warnings.filterwarnings("ignore", category=PydanticDeprecatedSince20)
warnings.filterwarnings("ignore", category=ResourceWarning)

KB_PATH = Path("plane_kb.json")


def _load_kb() -> dict[str, Any]:
    if not KB_PATH.exists():
        return {"planes": []}
    try:
        data = json.loads(KB_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("planes"), list):
            return data
    except json.JSONDecodeError:
        pass
    return {"planes": []}


def _save_kb(data: dict[str, Any]) -> None:
    tmp_path = KB_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp_path.replace(KB_PATH)


def search_web_for_planes(query: str, max_results: int = 8) -> str:
    """Search the internet for airplane model names and return snippets."""
    safe_limit = max(1, min(max_results, 15))
    results: list[dict[str, str]] = []
    try:
        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=safe_limit):
                results.append(
                    {
                        "title": item.get("title", ""),
                        "snippet": item.get("body", ""),
                        "url": item.get("href", ""),
                    }
                )
    except Exception as exc:
        return json.dumps({"error": str(exc), "results": []})
    return json.dumps({"query": query, "results": results})


def check_existing_planes() -> str:
    """List aircraft model names already stored in the non-structured JSON database."""
    kb = _load_kb()
    existing = [entry.get("name", "") for entry in kb["planes"] if entry.get("name")]
    return json.dumps({"count": len(existing), "existing_planes": existing[-100:]})


def save_discovered_planes(plane_names: list[str], source: str = "web_search") -> str:
    """Save new, non-duplicate aircraft model names into the JSON database."""
    if isinstance(plane_names, str):
        try:
            plane_names = json.loads(plane_names)
        except json.JSONDecodeError:
            return "Expected a JSON list of strings for plane_names."
    if not isinstance(plane_names, list):
        return "Expected a list of strings for plane_names."

    kb = _load_kb()
    seen_lower = {
        str(item.get("name", "")).strip().lower()
        for item in kb["planes"]
        if item.get("name")
    }

    added: list[str] = []
    for raw in plane_names:
        if not isinstance(raw, str):
            continue
        clean = " ".join(raw.strip().split())
        if not clean:
            continue
        key = clean.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            record = {
                "name": clean,
                "source": source,
                "collected": False,
            }
            kb["planes"].append(record)
            added.append(clean)

    _save_kb(kb)
    return json.dumps(
        {"added_count": len(added), "added": added, "total_in_db": len(kb["planes"])}
    )


async def discover_plane_names(count: int = 5, topic: str = "aircraft models") -> list[str]:
    """Discover new aircraft model names via web search and persist them in a JSON KB."""
    if count < 1:
        raise ValueError("count must be at least 1")

    submitted_names: list[str] = []

    def submit_plane_names(plane_names: list[str]) -> str:
        """Finalize and return the discovered aircraft model names for the caller."""
        if isinstance(plane_names, str):
            try:
                plane_names = json.loads(plane_names)
            except json.JSONDecodeError:
                return "Expected an array of aircraft model names."
        if not isinstance(plane_names, list):
            return "Expected an array of aircraft model names."

        cleaned = [
            " ".join(name.strip().split())
            for name in plane_names
            if isinstance(name, str) and name.strip()
        ]
        deduped = list(dict.fromkeys(cleaned))[:count]
        submitted_names[:] = deduped
        if deduped:
            save_discovered_planes(deduped, source="discover_agent")
        return f"Submitted and saved {len(deduped)} aircraft model names."

    tools = [
        FunctionTool.from_defaults(fn=check_existing_planes),
        FunctionTool.from_defaults(fn=search_web_for_planes),
        FunctionTool.from_defaults(fn=save_discovered_planes),
        FunctionTool.from_defaults(fn=submit_plane_names, return_direct=True),
    ]

    llm = Ollama(model="llama3.2:3b", request_timeout=120.0)
    try:
        agent = FunctionAgent(
            tools=tools,
            llm=llm,
            system_prompt=(
                "You discover real airplane model names (manufacturer + model) for an image collector. "
                "First call check_existing_planes so you do not repeat already-saved planes. "
                "Use search_web_for_planes to find real aircraft names from the web. "
                "Use only manufacturer + model names (never prepend airline names like 'Aeroflot' or 'Delta'), "
                "and avoid listing multiple minor sub-variants of the same model unless needed. "
                "Call save_discovered_planes with new names you find, then call submit_plane_names "
                "once with up to the requested count of distinct plane names."
            ),
            streaming=False,
        )

        prompt = (
            f"Find up to {count} distinct real airplane models related to '{topic}' "
            f"that are not already in the database."
        )
        await agent.run(user_msg=prompt)

        if not submitted_names:
            response = await llm.acomplete(
                prompt + " Return only JSON matching the schema.",
                format={
                    "type": "object",
                    "properties": {
                        "plane_names": {"type": "array", "items": {"type": "string"}}
                    },
                    "required": ["plane_names"],
                },
            )
            try:
                parsed = json.loads(response.text)
                if isinstance(parsed, dict):
                    submit_plane_names(parsed.get("plane_names", []))
            except json.JSONDecodeError:
                pass

        if not submitted_names:
            raise ValueError("The agent did not submit any aircraft model names")

        return submitted_names
    finally:
        close_fn = getattr(llm, "aclose", None) or getattr(llm, "close", None)
        if callable(close_fn):
            res = close_fn()
            if asyncio.iscoroutine(res):
                await res


if __name__ == "__main__":
    discovered = asyncio.run(discover_plane_names(count=20, topic="commercial jetliners"))
    for name in discovered:
        print(name)