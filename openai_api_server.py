#!/usr/bin/env python3
"""
OpenAI-compatible API Server for GPTResearcher

This server provides an OpenAI-compatible API endpoint that wraps GPTResearcher's
agentic research capabilities, allowing direct integration with clients like OpenWebUI.

Uses the correct GPTResearcher API as documented in:
https://docs.gptr.dev/docs/gpt-researcher/gptr/pip-package#fastapi-example
"""

import os
import uuid
import logging
import time
from typing import List, Optional, Dict, Any, Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s][%(levelname)s] - %(message)s',
)
logger = logging.getLogger(__name__)

# Import GPTResearcher components
try:
    from gpt_researcher import GPTResearcher
    logger.info("GPTResearcher imported successfully")
except ImportError as e:
    logger.error(f"Failed to import GPTResearcher: {e}")
    raise

# Initialize FastAPI app
app = FastAPI(
    title="GPTResearcher OpenAI API",
    description="OpenAI-compatible API for GPTResearcher agentic research",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Models for OpenAI compatibility
class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str
    name: Optional[str] = None

class ChatCompletionRequest(BaseModel):
    model: str = "gpt-researcher"
    messages: List[ChatMessage]
    max_tokens: Optional[int] = 4096
    temperature: Optional[float] = 0.7
    top_p: Optional[float] = 1.0
    n: Optional[int] = 1
    stream: Optional[bool] = False
    stop: Optional[List[str]] = None
    presence_penalty: Optional[float] = 0.0
    frequency_penalty: Optional[float] = 0.0
    user: Optional[str] = None
    
    # GPTResearcher specific parameters
    report_type: Optional[str] = "research_report"  # research_report, resource_report, outline_report
    research_quality: Optional[str] = "medium"  # light, medium, deep
    include_sources: Optional[bool] = True
    include_costs: Optional[bool] = False

class ChatCompletionChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: Literal["stop", "length", "content_filter", "tool_calls"] = "stop"

class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: List[ChatCompletionChoice]
    usage: Optional[Dict[str, int]] = None
    research_metadata: Optional[Dict[str, Any]] = None

def get_api_key(request: Request) -> Optional[str]:
    """Extract API key from request headers or query params"""
    # Check Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ")[1]
    
    # Check API key from query params
    api_key = request.query_params.get("api_key")
    if api_key:
        return api_key
    
    # Check from environment variable (for development)
    env_api_key = os.getenv("OPENAI_API_KEY", os.getenv("API_KEY"))
    return env_api_key

def validate_api_key(api_key: Optional[str]) -> bool:
    """Validate API key if authentication is enabled"""
    required_key = os.getenv("OPENAI_API_SERVER_KEY")
    if not required_key:
        return True  # No key required
    
    return api_key == required_key

async def perform_gpt_research(query: str, report_type: str = "research_report") -> Dict[str, Any]:
    """Perform research using GPTResearcher with correct API"""
    try:
        logger.info(f"Performing research: {query} (type: {report_type})")
        
        # Initialize GPTResearcher correctly per official documentation
        researcher = GPTResearcher(
            query=query,
            report_type=report_type
        )
        
        # Conduct research using correct method
        research_result = await researcher.conduct_research()
        
        # Generate report using correct method
        report = await researcher.write_report()
        
        # Get additional data using official API methods
        research_context = researcher.get_research_context()
        research_costs = researcher.get_costs()
        research_images = researcher.get_research_images()
        research_sources = researcher.get_research_sources()
        source_urls = researcher.get_source_urls()
        
        logger.info(f"Research completed successfully for: {query}")
        
        return {
            "report": report,
            "context": research_context,
            "costs": research_costs,
            "images": research_images,
            "sources": research_sources,
            "source_urls": source_urls,
            "success": True
        }
        
    except Exception as e:
        logger.error(f"Research failed: {e}")
        return {
            "error": str(e),
            "success": False
        }

@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
async def chat_completion(
    request: ChatCompletionRequest,
    req: Request
):
    """OpenAI-compatible chat completion endpoint using correct GPTResearcher API"""
    
    # Validate API key
    api_key = get_api_key(req)
    if not validate_api_key(api_key):
        raise HTTPException(
            status_code=401,
            detail={"error": {"message": "Invalid API key", "type": "invalid_request_error"}}
        )
    
    # Get the latest user message
    user_messages = [msg for msg in request.messages if msg.role == "user"]
    if not user_messages:
        raise HTTPException(
            status_code=400,
            detail={"error": {"message": "No user message provided", "type": "invalid_request_error"}}
        )
    
    user_message = user_messages[-1].content
    
    # Perform research using correct GPTResearcher API
    research_result = await perform_gpt_research(
        query=user_message,
        report_type=request.report_type
    )
    
    if not research_result["success"]:
        raise HTTPException(
            status_code=500,
            detail={"error": {"message": f"Research failed: {research_result['error']}", "type": "server_error"}}
        )
    
    # Create response message
    response_message = ChatMessage(
        role="assistant",
        content=research_result["report"]
    )
    
    # Calculate tokens (approximate)
    input_tokens = sum(len(msg.content) for msg in request.messages)
    output_tokens = len(research_result["report"])
    
    # Prepare metadata
    metadata = {}
    if request.include_sources:
        metadata["sources"] = research_result["source_urls"]
    if request.include_costs:
        metadata["costs"] = research_result["costs"]
    
    metadata.update({
        "report_type": request.report_type,
        "research_quality": request.research_quality,
        "num_sources": len(research_result["source_urls"]),
        "num_images": len(research_result["images"])
    })
    
    # Create OpenAI-compatible response
    response = ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4().hex}",
        created=int(time.time()),
        model=request.model,
        choices=[
            ChatCompletionChoice(
                index=0,
                message=response_message,
                finish_reason="stop"
            )
        ],
        usage={
            "prompt_tokens": input_tokens,
            "completion_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens
        },
        research_metadata=metadata
    )
    
    return response

@app.get("/v1/models")
async def list_models():
    """List available models"""
    return {
        "object": "list",
        "data": [
            {
                "id": "gpt-researcher",
                "object": "model",
                "created": int(time.time()),
                "owned_by": "gpt-researcher",
                "permission": [{"object": "model_permission", "allow_create_engine": False}],
            }
        ]
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "message": "GPTResearcher OpenAI API is running"}

if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("OPENAI_API_PORT", "8002"))
    host = os.getenv("OPENAI_API_HOST", "0.0.0.0")
    
    logger.info(f"Starting GPTResearcher OpenAI API server on {host}:{port}")
    logger.info(f"Using correct GPTResearcher API from official documentation")
    logger.info(f"OpenAPI docs available at http://{host}:{port}/docs")
    logger.info(f"Health check available at http://{host}:{port}/health")
    
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info"
    )