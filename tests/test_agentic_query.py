"""agentic_alexa_query through a real client with a sampling handler (fleet BUG-118)."""

from unittest.mock import AsyncMock, MagicMock

from fastmcp import Client
from mcp.types import CreateMessageRequestParams, SamplingMessage

from alexa_mcp.server import app


async def _spoken(reply: str, query: str, mock_tts: AsyncMock) -> tuple[str, str]:
    """Run the tool with a host LLM that answers `reply`; return (prompt it got, text spoken)."""
    prompts: list[str] = []

    async def llm(messages: list[SamplingMessage], params: CreateMessageRequestParams, context: object) -> str:
        prompts.append(messages[0].content.text)
        return reply

    async with Client(app, sampling_handler=llm) as client:
        await client.call_tool("agentic_alexa_query", {"query": query})
    mock_tts.assert_called_once()
    return prompts[0], mock_tts.call_args.args[0]


async def test_agentic_query_speaks_the_refined_command(
    mock_tts: AsyncMock, mock_stt: MagicMock, mock_audio: dict
) -> None:
    prompt, spoken = await _spoken('"Alexa, weather tomorrow"', "umm how will the weather be tomorrow", mock_tts)
    assert "umm how will the weather be tomorrow" in prompt
    assert spoken == "Alexa, weather tomorrow"


async def test_agentic_query_speaks_the_original_when_the_llm_returns_nothing(
    mock_tts: AsyncMock, mock_stt: MagicMock, mock_audio: dict
) -> None:
    _, spoken = await _spoken("", "what time is it", mock_tts)
    assert spoken == "Alexa, what time is it"
