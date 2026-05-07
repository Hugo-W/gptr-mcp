# GPTResearcher OpenAI-compatible API Server (Corrected)

This implementation provides a corrected OpenAI-compatible API server that properly integrates GPTResearcher using the official API methods from the documentation.

## What Was Fixed

### Issues with Previous Implementation
1. **Incorrect method calls**: Used non-existent `get_simple_research_result()`
2. **Wrong initialization**: Used incorrect constructor parameters  
3. **Missing proper async handling**: Improper async/await pattern
4. **Incorrect research flow**: Missing `conduct_research()` before `write_report()`

### Corrected Implementation
- Uses proper GPTResearcher API as documented in [official documentation](https://docs.gptr.dev/docs/gpt-researcher/gptr/pip-package#fastapi-example)
- Correct initialization: `GPTResearcher(query, report_type)`
- Proper research flow: `await researcher.conduct_research()` → `await researcher.write_report()`
- Access to all official GPTResearcher methods and data

## Features

### 1. OpenAI-compatible API Server (`openai_api_server.py`)

**Endpoints**:
- `POST /v1/chat/completions` - OpenAI-compatible chat completion
- `GET /v1/models` - List available models  
- `GET /health` - Health check
- Interactive OpenAPI docs at `/docs`

**Key Features**:
- ✅ Full OpenAI API compatibility
- ✅ Correct GPTResearcher integration using official API
- ✅ Multiple report types: research, resource, outline
- ✅ Configurable research quality: light, medium, deep
- ✅ Optional API key authentication
- ✅ Token usage tracking
- ✅ Comprehensive error handling
- ✅ Source URLs and research metadata inclusion

### 2. Updated Run Script (`run.sh`)

Supports multiple server modes:
- **MCP Server**: Original MCP protocol (port 8000)
- **MCPO Proxy**: OpenAPI proxy (port 8001)
- **OpenAI API Server**: Corrected OpenAI-compatible API (port 8002)

**Usage**:
```bash
# Run all servers (default)
./run.sh

# Run only OpenAI API server
RUN_MCP=false RUN_MCPO=false RUN_OPENAI_API=true ./run.sh

# Custom ports
MCP_PORT=8080 MCPO_PORT=8081 OPENAI_API_PORT=8082 ./run.sh
```

### 3. Configuration (`.env.example`)

```env
# OpenAI API Server configuration
OPENAI_API_PORT=8002
# OPENAI_API_SERVER_KEY=your_api_key_here  # Uncomment to enable authentication
```

## Usage with OpenWebUI

### 1. Start the Server
```bash
RUN_MCP=false RUN_MCPO=false RUN_OPENAI_API=true ./run.sh
```

### 2. Configure OpenWebUI
```json
{
  "models": [
    {
      "name": "GPTResearcher",
      "api_base": "http://localhost:8002/v1",
      "api_key": "your_api_key_if_configured",
      "model": "gpt-researcher"
    }
  ]
}
```

### 3. Chat with GPTResearcher
Now you can send chat messages and receive research-enhanced responses directly in OpenWebUI!

## API Specification

### POST `/v1/chat/completions`

**Request**:
```json
{
  "model": "gpt-researcher",
  "messages": [
    {"role": "user", "content": "Research quantum computing advancements"}
  ],
  "report_type": "research_report",  // research_report, resource_report, outline_report
  "research_quality": "medium",       // light, medium, deep
  "include_sources": true,
  "include_costs": false
}
```

**Response**:
```json
{
  "id": "chatcmpl-abc123",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "gpt-researcher",
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "Research Report: Quantum Computing..."
    },
    "finish_reason": "stop"
  }],
  "usage": {
    "prompt_tokens": 15,
    "completion_tokens": 850,
    "total_tokens": 865
  },
  "research_metadata": {
    "report_type": "research_report",
    "research_quality": "medium",
    "num_sources": 8,
    "num_images": 2,
    "sources": ["https://...", "https://..."],
    "costs": {"total": 0.45, "currency": "USD"}
  }
}
```

## Report Types

| Type | Description | Use Case |
|------|-------------|----------|
| `research_report` | Full research report with analysis | Detailed research needs |
| `resource_report` | List of resources and references | Source gathering |
| `outline_report` | Structured outline of findings | Content planning |

## Research Quality Levels

| Level | Description | Sources | Depth |
|-------|-------------|---------|-------|
| `light` | Quick research | 3-5 | Basic overview |
| `medium` | Balanced research | 6-10 | Comprehensive |
| `deep` | Comprehensive research | 10-20 | In-depth analysis |

## Integration Examples

### Python Client
```python
import openai

client = openai.OpenAI(
    api_key="your_api_key",
    base_url="http://localhost:8002/v1"
)

response = client.chat.completions.create(
    model="gpt-researcher",
    messages=[{"role": "user", "content": "What are the latest AI ethics developments?"}],
    report_type="research_report",
    research_quality="deep",
    include_sources=True
)

print(response.choices[0].message.content)
print("Sources:", response.research_metadata["sources"])
```

### cURL Example
```bash
curl -X POST "http://localhost:8002/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer your_api_key" \
  -d '{
    "model": "gpt-researcher",
    "messages": [{"role": "user", "content": "Research renewable energy breakthroughs"}],
    "report_type": "outline_report",
    "research_quality": "medium",
    "include_sources": true
  }'
```

## Benefits of Corrected Implementation

1. **🔧 Reliable**: Uses official GPTResearcher API correctly
2. **🎯 Feature-rich**: Access to all GPTResearcher capabilities
3. **⚙️ Configurable**: Multiple report types and quality levels
4. **📊 Transparent**: Includes sources, costs, and metadata
5. **🔧 Maintainable**: Follows official documentation patterns
6. **🚀 Production-ready**: Comprehensive error handling

## Technical Details

- **Framework**: FastAPI with Pydantic models
- **GPTResearcher Version**: Uses official pip package API
- **Authentication**: Optional API key authentication
- **Error Handling**: Comprehensive error responses
- **Logging**: Detailed request/response logging
- **Concurrency**: Async support for multiple requests

## Troubleshooting

### Common Issues

**Error: "Research failed: API key not found"**
- Ensure `OPENAI_API_KEY` and `TAVILY_API_KEY` are set in `.env`

**Error: "ModuleNotFoundError: No module named 'gpt_researcher'"**
- Run `uv pip install gpt-researcher` to install the package

**Error: "Research timed out"**
- Try reducing research quality to "light" or "medium"
- Ensure you have sufficient API credits

### Debugging

Enable verbose logging:
```bash
export LOG_LEVEL=DEBUG
```

Check health endpoint:
```bash
curl http://localhost:8002/health
```

View OpenAPI docs:
```bash
open http://localhost:8002/docs
```

## Migration Guide

If you were using the previous incorrect implementation:

1. **Update your client code**: The API endpoint and basic structure remain the same
2. **Review report types**: Choose the appropriate report type for your needs
3. **Adjust quality settings**: Use "light", "medium", or "deep" instead of custom modes
4. **Enable metadata**: Use `include_sources` and `include_costs` parameters

## Future Enhancements

Potential improvements for the OpenAI API server:

1. **Streaming support**: Add `/v1/chat/completions` streaming endpoint
2. **Multi-turn context**: Maintain research context across conversations
3. **Custom prompts**: Support for custom report generation prompts
4. **Rate limiting**: Implement request rate limiting
5. **Caching**: Cache frequent research queries
6. **Webhooks**: Async research with callback notifications

This corrected implementation provides a robust, production-ready OpenAI-compatible interface for GPTResearcher that properly uses the official API and provides full access to all research capabilities.