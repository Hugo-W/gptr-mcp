"""
GPT Researcher MCP Server

This script implements an MCP server for GPT Researcher, allowing AI assistants
to conduct web research and generate reports via the MCP protocol.
"""

import os
import sys
import uuid
import inspect
import logging
import httpx


class _MCPStdoutFilter:
    """Redirect non-JSON-RPC output to stderr, keeping stdout clean for MCP protocol.

    MCP stdio transport requires stdout to contain ONLY newline-delimited JSON-RPC
    messages. Libraries (FastMCP banner, rich, etc.) print human-readable output to
    stdout, which corrupts the protocol stream. This filter intercepts writes to
    sys.stdout and:
      - Passes through lines that look like JSON-RPC messages (contain "jsonrpc")
      - Redirects everything else to stderr
    """

    def __init__(self, real_stdout, real_stderr):
        self._stdout = real_stdout
        self._stderr = real_stderr
        self._buffer = ""

    def write(self, data):
        self._buffer += data
        # Process complete lines
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line_with_nl = line + "\n"
            stripped = line.strip()
            if stripped.startswith("{") and '"jsonrpc"' in stripped:
                # Valid JSON-RPC message — pass through to real stdout
                self._stdout.write(line_with_nl)
                self._stdout.flush()
            elif stripped:
                # Non-protocol output — send to stderr
                self._stderr.write(line_with_nl)
                self._stderr.flush()

    def flush(self):
        # Flush any remaining buffer
        if self._buffer.strip():
            stripped = self._buffer.strip()
            if stripped.startswith("{") and '"jsonrpc"' in stripped:
                self._stdout.write(self._buffer)
                self._stdout.flush()
            else:
                self._stderr.write(self._buffer)
                self._stderr.flush()
            self._buffer = ""
        self._stdout.flush()
        self._stderr.flush()

    def __getattr__(self, name):
        return getattr(self._stdout, name)


# Install the filter before any imports that might print to stdout
_real_stdout = sys.stdout
_real_stderr = sys.stderr
sys.stdout = _MCPStdoutFilter(_real_stdout, _real_stderr)
from typing import Dict, Any, Optional, List
from dotenv import load_dotenv
from fastapi.responses import JSONResponse
from fastmcp import FastMCP
from gpt_researcher import GPTResearcher
from gpt_researcher.utils.llm import create_chat_completion

# Load environment variables
load_dotenv()

via_openrouter = False
openrouter_headers = {}
if os.getenv('OPENAI_BASE_URL') and 'openrouter' in os.getenv('OPENAI_BASE_URL'):
    via_openrouter=True
    openrouter_headers={
            "HTTP-Referer": "https://docs.gpt.dev", # Your app's URL
            "X-OpenRouter-Title": "GPT Researcher", # Your app's display name
            "X-OpenRouter-Categories": "writing-assistant,personal-agent",
    }


def test_openrouter_connectivity() -> bool:
    """
    Test if OpenRouter API is accessible from the current network.
    Returns True if reachable, False if blocked/failing.
    """
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get('https://openrouter.ai/api/v1/models', timeout=5.0)
            return response.status_code < 500
    except Exception:
        return False


def apply_fallback_config():
    """
    Apply fallback configuration when OpenRouter is blocked.
    Switches to Mistral for LLM models and Exa for search retriever.
    """
    global via_openrouter, openrouter_headers
    
    # Override LLM model environment variables
    os.environ['FAST_LLM'] = 'mistralai:ministral-8b-2512'
    os.environ['SMART_LLM'] = 'mistralai:mistral-medium-3-5'
    os.environ['STRATEGIC_LLM'] = 'mistralai:mistral-small-2603'
    
    # Override retriever
    os.environ['RETRIEVER'] = 'exa'
    
    # Disable OpenRouter headers
    via_openrouter = False
    openrouter_headers = {}
    
    logger.warning("OpenRouter is not accessible, falling back to Mistral (LLM) and Exa (search)")


from utils import (
    research_store,
    create_success_response, 
    handle_exception,
    get_researcher_by_id, 
    format_sources_for_response,
    format_context_with_sources, 
    store_research_results,
    create_research_prompt
)

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s][%(levelname)s] - %(message)s',
)

logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP(
    name="GPT Researcher"
)

# Initialize researchers dictionary
if not hasattr(mcp, "researchers"):
    mcp.researchers = {}


@mcp.resource("research://{topic}")
async def research_resource(topic: str) -> str:
    """
    Provide research context for a given topic directly as a resource.
    
    This allows LLMs to access web-sourced information without explicit function calls.
    
    Args:
        topic: The research topic or query
        
    Returns:
        String containing the research context with source information
    """
    # Check if we've already researched this topic
    if topic in research_store:
        logger.info(f"Returning cached research for topic: {topic}")
        return research_store[topic]["context"]
    
    # If not, conduct the research
    logger.info(f"Conducting new research for resource on topic: {topic}")
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(topic, headers=openrouter_headers if via_openrouter else None)
    
    try:
        # Conduct the research
        await researcher.conduct_research()
        
        # Get the context and sources
        context = researcher.get_research_context()
        sources = researcher.get_research_sources()
        source_urls = researcher.get_source_urls()
        
        # Format with sources included
        formatted_context = format_context_with_sources(topic, context, sources)
        
        # Store for future use
        store_research_results(topic, context, sources, source_urls, formatted_context)
        
        return formatted_context
    except Exception as e:
        return f"Error conducting research on '{topic}': {str(e)}"


@mcp.tool()
async def deep_research(query: str) -> Dict[str, Any]:
    """
    Conduct a web deep research on a given query using GPT Researcher. 
    Use this tool when you need time-sensitive, real-time information like stock prices, news, people, specific knowledge, etc.
    
    Args:
        query: The research query or topic
        
    Returns:
        Dict containing research status, ID, and the actual research context and sources
        that can be used directly by LLMs for context enrichment
    """
    logger.info(f"Conducting research on query: {query}...")
    
    # Generate a unique ID for this research session
    research_id = str(uuid.uuid4())
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(query, headers=openrouter_headers if via_openrouter else None)
    
    # Start research
    try:
        await researcher.conduct_research()
        mcp.researchers[research_id] = researcher
        logger.info(f"Research completed for ID: {research_id}")
        
        # Get the research context and sources
        context = researcher.get_research_context()
        sources = researcher.get_research_sources()
        source_urls = researcher.get_source_urls()
        
        # Store in the research store for the resource API
        store_research_results(query, context, sources, source_urls)
        
        return create_success_response({
            "research_id": research_id,
            "query": query,
            "source_count": len(sources),
            "context": context,
            "sources": format_sources_for_response(sources),
            "source_urls": source_urls
        })
    except Exception as e:
        return handle_exception(e, "Research")


@mcp.tool()
async def quick_search(
    query: str,
    max_results: Optional[int] = None,
    query_domains: Optional[List[str]] = None,
    aggregated_summary: bool = False,
) -> Dict[str, Any]:
    """
    Perform a quick web search and return result snippets.

    This optimizes for speed over quality and is useful when an LLM doesn't need
    in-depth information. The search backend uses its configured default breadth;
    ``max_results`` caps the number of results returned by this MCP tool.

    Args:
        query: The search query.
        max_results: Optional positive maximum number of results to return.
        query_domains: Optional domains to restrict the search to.
        aggregated_summary: Return an LLM-generated summary instead of result items.

    Returns:
        Dict containing search results and snippets.
    """
    if max_results is not None and max_results < 1:
        return handle_exception(
            ValueError("max_results must be a positive integer"),
            "Quick search",
        )
    logger.info(f"Performing quick search on query: {query}...")
    
    # Generate a unique ID for this search session
    search_id = str(uuid.uuid4())
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(query, headers=openrouter_headers if via_openrouter else None)
    
    try:
        if max_results is None:
            # Preserve the upstream implementation when using its defaults.
            search_results = await researcher.quick_search(
                query=query,
                query_domains=query_domains,
                aggregated_summary=aggregated_summary,
            )
        else:
            # GPT Researcher 0.14.x does not thread max_results through
            # quick_search(), but each concrete retriever accepts it. Construct
            # the selected retriever directly so breadth affects the provider
            # request rather than merely truncating the response afterward.
            retriever_cls = researcher.retrievers[0]
            retriever_kwargs = {"query_domains": query_domains}
            if "mcpretriever" in retriever_cls.__name__.lower():
                retriever_kwargs["researcher"] = researcher
            retriever = retriever_cls(query, **retriever_kwargs)
            search_method = retriever.search
            if "max_results" not in inspect.signature(search_method).parameters:
                raise TypeError(
                    f"The configured retriever {retriever_cls.__name__} does not "
                    "support max_results"
                )
            raw_results = search_method(max_results=max_results)
            search_results = await raw_results if inspect.isawaitable(raw_results) else raw_results

            if aggregated_summary:
                context = ""
                for i, result in enumerate(search_results or [], 1):
                    context += (
                        f"[{i}] {result.get('title', '')}: "
                        f"{result.get('content', result.get('body', ''))} "
                        f"({result.get('url', result.get('href', ''))})\\n\\n"
                    )
                search_results = await create_chat_completion(
                    model=researcher.cfg.smart_llm_model,
                    messages=[{
                        "role": "user",
                        "content": researcher.prompt_family.generate_quick_summary_prompt(
                            query, context
                        ),
                    }],
                    llm_provider=researcher.cfg.smart_llm_provider,
                    max_tokens=researcher.cfg.smart_token_limit,
                    llm_kwargs=researcher.cfg.llm_kwargs,
                    cost_callback=researcher.add_costs,
                )

        mcp.researchers[search_id] = researcher
        logger.info(f"Quick search completed for ID: {search_id}")
        
        return create_success_response({
            "search_id": search_id,
            "query": query,
            "result_count": len(search_results) if search_results else 0,
            "search_results": search_results
        })
    except Exception as e:
        return handle_exception(e, "Quick search")


@mcp.tool()
async def write_report(research_id: str, custom_prompt: Optional[str] = None) -> Dict[str, Any]:
    """
    Generate a report based on previously conducted research.
    
    Args:
        research_id: The ID of the research session from deep_research
        custom_prompt: Optional custom prompt for report generation
        
    Returns:
        Dict containing the report content and metadata
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    logger.info(f"Generating report for research ID: {research_id}")
    
    try:
        # Generate report
        report = await researcher.write_report(custom_prompt=custom_prompt)
        
        # Get additional information
        sources = researcher.get_research_sources()
        costs = researcher.get_costs()
        
        return create_success_response({
            "report": report,
            "source_count": len(sources),
            "costs": costs
        })
    except Exception as e:
        return handle_exception(e, "Report generation")


@mcp.tool()
async def get_research_sources(research_id: str) -> Dict[str, Any]:
    """
    Get the sources used in the research.
    
    Args:
        research_id: The ID of the research session
        
    Returns:
        Dict containing the research sources
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    sources = researcher.get_research_sources()
    source_urls = researcher.get_source_urls()
    
    return create_success_response({
        "sources": format_sources_for_response(sources),
        "source_urls": source_urls
    })


@mcp.tool()
async def get_research_context(research_id: str) -> Dict[str, Any]:
    """
    Get the full context of the research.
    
    Args:
        research_id: The ID of the research session
        
    Returns:
        Dict containing the research context
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    context = researcher.get_research_context()
    
    return create_success_response({
        "context": context
    })


@mcp.prompt()
def research_query(topic: str, goal: str, report_format: str = "research_report") -> str:
    """
    Create a research query prompt for GPT Researcher.
    
    Args:
        topic: The topic to research
        goal: The goal or specific question to answer
        report_format: The format of the report to generate
        
    Returns:
        A formatted prompt for research
    """
    return create_research_prompt(topic, goal, report_format)

@mcp.custom_route("/health", methods=["GET"])
async def health_check(request):
    return JSONResponse({"status": "healthy", "service": "mcp-server"})

def run_server():
    """Run the MCP server using FastMCP's built-in event loop handling."""
    # Check if API keys are set
    if not os.getenv("OPENAI_API_KEY"):
        logger.error("OPENAI_API_KEY not found. Please set it in your .env file.")
        return

    # Smoke test: Check if OpenRouter is accessible, fallback if not
    logger.info("Testing OpenRouter connectivity...")
    if not test_openrouter_connectivity():
        apply_fallback_config()
    else:
        logger.info("OpenRouter is accessible, using OpenRouter configuration")

    # Determine transport based on environment
    transport = os.getenv("MCP_TRANSPORT", "stdio").lower()
    
    # Get port from environment, default to 8000
    port = int(os.getenv("MCP_PORT", "8000"))
    
    # Auto-detect Docker environment
    if os.path.exists("/.dockerenv") or os.getenv("DOCKER_CONTAINER"):
        transport = "sse"
        logger.info("Docker environment detected, using SSE transport")
    
    # Add startup message (explicitly to stderr — stdout is reserved for MCP protocol)
    logger.info(f"Starting GPT Researcher MCP Server with {transport} transport on port {port}...")
    print(f"🚀 GPT Researcher MCP Server starting with {transport} transport on port {port}...", file=sys.stderr)
    print("   Check researcher_mcp_server.log for details", file=sys.stderr)

    # Let FastMCP handle the event loop
    try:
        if transport == "stdio":
            logger.info("Using STDIO transport (Claude Desktop compatible)")
            mcp.run(transport="stdio")
        elif transport == "sse":
            mcp.run(transport="sse", host="0.0.0.0", port=port)
        elif transport == "streamable-http":
            mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
        else:
            raise ValueError(f"Unsupported transport: {transport}")

        # Note: If we reach here, the server has stopped
        logger.info("MCP Server is running...")
        while True:
            pass  # Keep the process alive
    except Exception as e:
        logger.error(f"Error running MCP server: {str(e)}")
        print(f"❌ MCP Server error: {str(e)}", file=sys.stderr)
        return

    print("✅ MCP Server stopped", file=sys.stderr)


if __name__ == "__main__":
    # Use the non-async approach to avoid asyncio nesting issues
    run_server()
