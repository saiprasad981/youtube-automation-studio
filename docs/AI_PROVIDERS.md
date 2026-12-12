# AI Providers & Intelligent Model Router

YouTube Automation Studio supports multiple AI providers simultaneously:
- **Google Gemini** (`gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.0-flash-lite`)
- **OpenAI** (`gpt-4o-mini`, `gpt-4o`, `o3-mini`)
- **Anthropic** (`claude-3-5-haiku-latest`, `claude-3-7-sonnet-latest`)
- **Local Ollama** (`llama3.2`, `llava`)
- **OpenAI-Compatible Endpoints** (LM Studio, vLLM, OpenRouter, etc.)

## Task-Based Routing
- `simple_title`, `bulk_metadata`, `description`: prioritizes fast, cost-efficient models.
- `video_analysis`: prioritizes multimodal (`vision`/`video`) models using extracted FFmpeg keyframes.
- `research`, `error_diagnosis`: prioritizes strong reasoning models.

## Fallback & Safety Rules
- Transient errors (HTTP 429, 5xx, timeouts) trigger exponential backoff and automatic fallback to the next eligible model/provider.
- Invalid API keys (HTTP 401/403) and insufficient-credit errors (HTTP 402) are NOT retried endlessly on the same key.
- Daily and monthly USD spending limits are enforced locally before dispatching requests.
- **No AI key required**: All manual editing, scheduling, uploading, and Content Rewards features work without configuring any AI key.
