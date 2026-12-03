import asyncio
import json

from llama_index.core.agent.workflow import FunctionAgent
from llama_index.core.tools import FunctionTool
from llama_index.llms.ollama import Ollama


async def discover_plane_names(count: int = 5) -> list[str]:
    """Suggest up to count aircraft model names for image collection."""
    if count < 1:
        raise ValueError("count must be at least 1")

    names: list[str] = []

    def submit_plane_names(plane_names: list[str]) -> str:
        """Submit the list of aircraft model names for image collection."""
        if isinstance(plane_names, str):
            try:
                plane_names = json.loads(plane_names)
            except json.JSONDecodeError:
                return "Expected an array of aircraft model names."
        if not isinstance(plane_names, list):
            return "Expected an array of aircraft model names."
        cleaned = [
            name.strip() for name in plane_names if isinstance(name, str) and name.strip()
        ]
        names[:] = list(dict.fromkeys(cleaned))[:count]
        return f"Submitted {len(names)} aircraft model names."

    llm = Ollama(model="llama3.2:3b", request_timeout=120.0)
    agent = FunctionAgent(
        tools=[FunctionTool.from_defaults(fn=submit_plane_names, return_direct=True)],
        llm=llm,
        system_prompt=(
            "You suggest real airplane models for an image dataset. "
            "Include each manufacturer's name and model designation. "
            "Call submit_plane_names once with all the distinct names you suggest."
        ),
        streaming=False,
    )
    prompt = f"Suggest {count} distinct real airplane models with manufacturer names."
    await agent.run(user_msg=prompt)
    if not names:
        response = await llm.acomplete(
            prompt + " Return the names in the plane_names field.",
            format={
                "type": "object",
                "properties": {
                    "plane_names": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["plane_names"],
            },
        )
        submit_plane_names(json.loads(response.text)["plane_names"])

    if not names:
        raise ValueError("The agent did not submit any aircraft model names")
    return names


if __name__ == "__main__":
    for plane_name in asyncio.run(discover_plane_names()):
        print(plane_name)
