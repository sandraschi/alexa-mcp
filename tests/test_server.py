from unittest.mock import AsyncMock, MagicMock

import pytest

from alexa_mcp.server import app


@pytest.mark.asyncio
async def test_speak_command(mock_tts: AsyncMock) -> None:
    """Verify the speak_command tool call."""
    result = await app.call_tool("speak_command", {"text": "Hello Alexa"})
    # FastMCP 3.2 returns ToolResult, we need to check the text content
    text_content = result.content[0].text
    assert "Successfully synthesized" in text_content
    mock_tts.assert_called_once()


@pytest.mark.asyncio
async def test_interact_flow(
    mock_tts: AsyncMock,
    mock_stt: MagicMock,
    mock_audio: dict,
) -> None:
    """Verify the full interact tool flow."""
    result = await app.call_tool("interact", {"command": "what time is it", "wait_for_response": True})

    # Check that "Alexa" was prepended
    mock_tts.assert_called_once()
    args, _ = mock_tts.call_args
    assert args[0].startswith("Alexa,")

    text_content = result.content[0].text
    assert "Alexa Interaction Report" in text_content
    assert "the weather is sunny" in text_content


@pytest.mark.asyncio
async def test_docs_help() -> None:
    """Verify the docs_help tool."""
    result = await app.call_tool("docs_help", {})
    text_content = result.content[0].text
    assert "Alexa MCP Technical Documentation" in text_content


@pytest.mark.asyncio
async def test_speak_command_with_a_japanese_locale(mock_tts: AsyncMock) -> None:
    """A per-call locale picks that language's voice (Alexa+ switched to Japanese)."""
    await app.call_tool("speak_command", {"text": "Alexa, \u4eca\u4f55\u6642\uff1f", "locale": "ja-JP"})
    assert mock_tts.call_args.kwargs["voice"] == "ja-JP-NanamiNeural"


@pytest.mark.asyncio
async def test_interact_in_japanese_listens_in_japanese(
    mock_tts: AsyncMock,
    mock_stt: MagicMock,
    mock_audio: dict,
) -> None:
    """Interact speaks with the Japanese voice, transcribes as Japanese and reports how it listened."""
    result = await app.call_tool("interact", {"command": "\u4eca\u4f55\u6642\uff1f", "locale": "ja"})
    assert mock_tts.call_args.kwargs["voice"] == "ja-JP-NanamiNeural"
    assert mock_stt.call_args.kwargs["locale"] == "ja-JP"
    text_content = result.content[0].text
    assert "1.5 s of speech, ended on quiet" in text_content
    assert "ja-JP" in text_content


@pytest.mark.asyncio
async def test_interact_refuses_an_unknown_locale(mock_tts: AsyncMock) -> None:
    """An unsupported locale is an error, and nothing is spoken."""
    result = await app.call_tool("interact", {"command": "hello", "locale": "tlh-KL"})
    assert "unsupported locale" in result.content[0].text
    mock_tts.assert_not_called()
