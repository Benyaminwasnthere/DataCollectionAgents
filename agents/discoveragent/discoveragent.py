import asyncio
import inspect
import json
import logging
import re
import warnings
from pathlib import Path
from typing import Any

# Suppress warnings before importing llama_index / pydantic / ddgs
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=ResourceWarning)

from llama_index.core.agent.workflow import FunctionAgent
from llama_index.core.tools import FunctionTool
from llama_index.llms.ollama import Ollama

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("primp").setLevel(logging.WARNING)
logger = logging.getLogger("discover_agent")

KB_PATH = Path("plane_kb.json")


def _normalize_plane_key(name: str) -> str:
    """Normalize aircraft model names to catch near-duplicates like marketing nicknames."""
    cleaned = " ".join(name.strip().split()).lower()
    cleaned = re.sub(r"\bdreamliner\b", "", cleaned)
    return " ".join(cleaned.split())


def _load_kb() -> dict[str, Any]:
    if not KB_PATH.exists():
        return {"planes": []}
    try:
        data = json.loads(KB_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("planes"), list):
            return data
    except json.JSONDecodeError:
        logger.warning("Corrupt JSON in %s; starting with empty KB.", KB_PATH)
    return {"planes": []}


def _save_kb(data: dict[str, Any]) -> None:
    tmp_path = KB_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp_path.replace(KB_PATH)


def search_web_for_planes(query: str, max_results: int = 1000) -> str:
    """Search the internet for airplane model names and return snippets."""
    safe_limit = max(1, min(max_results, 15))
    logger.info("Tool search_web_for_planes(query=%r, max_results=%d)", query, safe_limit)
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
        logger.info("Search returned %d results for %r", len(results), query)
    except Exception as exc:
        logger.error("Search failed for %r: %s", query, exc)
        return json.dumps({"error": str(exc), "results": []})
    return json.dumps({"query": query, "results": results})


def check_existing_planes() -> str:
    """List aircraft model names already stored in the non-structured JSON database."""
    kb = _load_kb()
    existing = [entry.get("name", "") for entry in kb["planes"] if entry.get("name")]
    logger.info("Tool check_existing_planes -> %d planes in KB", len(existing))
    return json.dumps({"count": len(existing), "existing_planes": existing[-100:]})


def save_discovered_planes(plane_names: list[str], source: str = "web_search") -> str:
    """Save new, non-duplicate aircraft model names into the JSON database."""
    if isinstance(plane_names, str):
        try:
            plane_names = json.loads(plane_names)
        except json.JSONDecodeError:
            logger.warning("save_discovered_planes received invalid JSON string")
            return "Expected a JSON list of strings for plane_names."
    if not isinstance(plane_names, list):
        logger.warning("save_discovered_planes received non-list: %s", type(plane_names))
        return "Expected a list of strings for plane_names."

    kb = _load_kb()
    seen_keys = {
        _normalize_plane_key(str(item.get("name", "")))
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
        key = _normalize_plane_key(clean)
        if key and key not in seen_keys:
            seen_keys.add(key)
            kb["planes"].append(
                {
                    "name": clean,
                    "source": source,
                    "collected": False,
                }
            )
            added.append(clean)

    _save_kb(kb)
    logger.info(
        "Tool save_discovered_planes(source=%s) -> added %d new (total=%d)",
        source,
        len(added),
        len(kb["planes"]),
    )
    return json.dumps(
        {"added_count": len(added), "added": added, "total_in_db": len(kb["planes"])}
    )


async def _close_ollama(llm: Ollama) -> None:
    """Best-effort cleanup of Ollama async/sync HTTP clients."""
    for attr in ("async_client", "client"):
        client = getattr(llm, attr, None)
        if client is None:
            continue
        for method_name in ("aclose", "close"):
            fn = getattr(client, method_name, None)
            if callable(fn):
                try:
                    res = fn()
                    if inspect.isawaitable(res):
                        await res
                except Exception:
                    pass


async def discover_plane_names(count: int = 5, topic: str = "aircraft models") -> list[str]:
    """Discover new aircraft model names via web search and persist them in a JSON KB."""
    if count < 1:
        raise ValueError("count must be at least 1")

    logger.info("Starting discovery: count=%d, topic=%r", count, topic)
    submitted_names: list[str] = []

    def submit_plane_names(plane_names: list[str]) -> str:
        """Finalize and return the discovered aircraft model names for the caller."""
        if isinstance(plane_names, str):
            try:
                plane_names = json.loads(plane_names)
            except json.JSONDecodeError:
                logger.warning("submit_plane_names received non-JSON string")
                return "Expected an array of aircraft model names."
        if not isinstance(plane_names, list):
            logger.warning("submit_plane_names received non-list: %s", type(plane_names))
            return "Expected an array of aircraft model names."

        seen_keys: set[str] = set()
        deduped: list[str] = []
        for raw in plane_names:
            if not isinstance(raw, str):
                continue
            clean = " ".join(raw.strip().split())
            if not clean:
                continue
            key = _normalize_plane_key(clean)
            if key and key not in seen_keys:
                seen_keys.add(key)
                deduped.append(clean)
                if len(deduped) >= count:
                    break

        submitted_names[:] = deduped
        if deduped:
            save_discovered_planes(deduped, source="discover_agent")
        logger.info("Tool submit_plane_names finalized %d plane names", len(deduped))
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
        logger.info("Running FunctionAgent...")
        handler = agent.run(user_msg=prompt)
        await handler
        logger.info("FunctionAgent finished. Submitted so far: %d", len(submitted_names))

        if not submitted_names:
            logger.warning("Agent did not call submit_plane_names; trying JSON fallback...")
            try:
                response = await asyncio.wait_for(
                    llm.acomplete(
                        prompt + " Return only JSON matching the schema.",
                        format={
                            "type": "object",
                            "properties": {
                                "plane_names": {"type": "array", "items": {"type": "string"}}
                            },
                            "required": ["plane_names"],
                        },
                    ),
                    timeout=60.0,
                )
                parsed = json.loads(response.text)
                if isinstance(parsed, dict):
                    submit_plane_names(parsed.get("plane_names", []))
            except asyncio.TimeoutError:
                logger.error("Fallback llm.acomplete timed out after 60s")
            except json.JSONDecodeError:
                logger.warning("Fallback response was not valid JSON")

        if not submitted_names:
            raise ValueError("The agent did not submit any aircraft model names")

        return submitted_names
    finally:
        logger.info("Closing Ollama client...")
        await _close_ollama(llm)


if __name__ == "__main__":
    try:
        discovered = asyncio.run(
            discover_plane_names(count=20, topic="commercial jetliner models")
        )
    except KeyboardInterrupt:
        logger.warning("Interrupted by user (Ctrl+C).")
    else:
        logger.info("Returned %d models:", len(discovered))
        for name in discovered:
            print(name)