import asyncio
import os
import re
import json
from typing import Annotated, List
from pydantic import BaseModel
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureTextEmbedding
from semantic_kernel.connectors.memory.azure_ai_search import AzureAISearchCollection
from semantic_kernel.data import VectorSearchOptions
from semantic_kernel.contents import ChatHistory, StreamingChatMessageContent
from scorm_chat.chat_completion_services import Services, get_chat_completion_service_and_request_settings
from azure.search.documents.aio import SearchClient
from azure.search.documents.models import (
    VectorizedQuery,
    QueryType,
    QueryCaptionType,
    QueryAnswerType
)
from azure.core.credentials import AzureKeyCredential

from semantic_kernel.data.vector_search import add_vector_to_records

from semantic_kernel.functions import (
    KernelFunctionFromPrompt,
    KernelParameterMetadata,
)
from scorm_chat.scorm_data_model import ScormExtractSampleClass

from dotenv import load_dotenv, find_dotenv
# Load environment variables from .env file
load_dotenv(find_dotenv())

# sanity-check required keys
for var in (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_KEY",
):
    if not os.getenv(var):
        raise RuntimeError(f"Missing required env var: {var}")

COLLECTION_NAME = "suncor-scorm-content"

chat_completion_service = AzureChatCompletion(
    deployment_name= os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME"),
    api_key= os.getenv("AZURE_OPENAI_API_KEY"),
    endpoint= os.getenv("AZURE_OPENAI_ENDPOINT"),
    service_id="aoai-4o"
)

chat_completion_service2 = AzureChatCompletion(
    deployment_name= os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME2"),
    api_key= os.getenv("AZURE_OPENAI_API_KEY"),
    endpoint= os.getenv("AZURE_OPENAI_ENDPOINT"),
    service_id="aoai-4.1"
)
# --------------------------------------------------------------------------
# Helper to create a kernel with Azure Chat Completion
# --------------------------------------------------------------------------
def _create_kernel() -> Kernel:
    kernel = Kernel()
    
    kernel.add_service(chat_completion_service2)
    
    return kernel

print("AOAI endpoint:", os.getenv("AZURE_OPENAI_ENDPOINT"))
print("AOAI key set? ", bool(os.getenv("AZURE_OPENAI_API_KEY")))



async def enhance_query_with_llm(query: str) -> dict:
    """Use LLM to enhance and expand the user's query"""
    kernel = _create_kernel()
    
    enhancement_prompt = f"""Given the user's search query for industrial training content, enhance it by:
1. Identifying key concepts and synonyms
2. Expanding abbreviations and technical terms
3. Adding related safety/training terms
4. Suggesting alternative phrasings

User Query: "{query}"

Provide a JSON response with:
- enhanced_query: The improved search query
- key_concepts: List of important concepts
- search_terms: Additional related terms to search for

Format as valid JSON."""

    enhancement_function = KernelFunctionFromPrompt(
        function_name="enhance_query",
        prompt=enhancement_prompt
    )
    
    try:
        result = await kernel.invoke(enhancement_function, input=query)
        content = result.value[0].content if hasattr(result.value[0], "content") else str(result.value[0])
        # Clean and parse JSON
        content = re.sub(r"^```(?:json)?\s*|```$", "", content.strip(), flags=re.MULTILINE)
        return json.loads(content)
    except Exception as e:
        print(f"Query enhancement failed: {e}")
        return {"enhanced_query": query, "key_concepts": [], "search_terms": []}

async def scorm_agent_advanced(query: str, enhance_query: bool = True, top_k: int = 5) -> dict:
    """Enhanced SCORM agent with hybrid search and semantic features"""
    
    # Enhance query if requested
    enhancement_data = {}
    search_query = query
    if enhance_query:
        enhancement_data = await enhance_query_with_llm(query)
        search_query = enhancement_data.get("enhanced_query", query)
    
    # Set up embeddings
    emb = AzureTextEmbedding(
        service_id="emb",
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        deployment_name="text-embedding-ada-002",
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    )
    
    # Create search client for more advanced search
    search_client = SearchClient(
        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
        index_name=COLLECTION_NAME,
        credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY"))
    )
    
    try:
        # Generate embedding for vector search
        query_vector = (await emb.generate_raw_embeddings([search_query]))[0]
        
        # Create vector query
        vector_query = VectorizedQuery(
            vector=query_vector,
            k_nearest_neighbors=top_k * 2,  # Get more candidates
            fields="contentVector"
        )
        
        # Perform hybrid search with semantic ranking
        results = await search_client.search(
            search_text=search_query,
            vector_queries=[vector_query],
            query_type=QueryType.SEMANTIC,
            semantic_configuration_name="semantic-config",
            query_caption=QueryCaptionType.EXTRACTIVE,
            query_answer=QueryAnswerType.EXTRACTIVE,
            top=top_k,
            select=[
                "id", "packageId", "packageTitle", "filePath", 
                "contentType", "content", "chunkIndex", "totalChunks"
            ]
        )
        
        # Process results
        processed_results = []
        async for result in results:
            processed_result = {
                "content": result.get("content", ""),
                "source": f"{result.get('packageTitle', 'Unknown')} - {result.get('filePath', '')}",
                "content_type": result.get("contentType", ""),
                "score": result.get("@search.score", 0),
                "reranker_score": result.get("@search.reranker_score"),
                "captions": result.get("@search.captions", []),
                "answers": result.get("@search.answers", [])
            }
            processed_results.append(processed_result)
        
        return {
            "original_query": query,
            "enhanced_query": search_query if enhance_query else None,
            "enhancement_data": enhancement_data,
            "results": processed_results
        }
        
    except Exception as e:
        print(f"Error in advanced scorm_agent: {e}")
        return {
            "original_query": query,
            "enhanced_query": None,
            "enhancement_data": {},
            "results": []
        }
    finally:
        await search_client.close()
        
        
# --------------------------------------------------------------------------
# FAQ‐search “agent”
# --------------------------------------------------------------------------
async def scorm_agent(query: str) -> str:
    # set up embeddings + ACS collection
    emb = AzureTextEmbedding(
        service_id="emb",
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        deployment_name="text-embedding-ada-002",
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    )
    sk = Kernel()
    sk.add_service(emb)

    # Set environment variables that AzureAISearchCollection expects
    os.environ["AZURE_AI_SEARCH_ENDPOINT"] = os.getenv("AZURE_SEARCH_ENDPOINT")
    os.environ["AZURE_AI_SEARCH_API_KEY"] = os.getenv("AZURE_SEARCH_KEY")
    
    # Use AzureAISearchCollection without explicit credentials (it will use env vars)
    coll = AzureAISearchCollection(
        collection_name=COLLECTION_NAME,
        data_model_type=ScormExtractSampleClass,
    )
    
    try:
        vec = (await emb.generate_raw_embeddings([query]))[0]
        results = await coll.vectorized_search(
            vector=vec, options=VectorSearchOptions(vector_field_name="contentVector")  # Changed from "text_vector" to "contentVector"
        )
        top_chunks: list[str] = []
        async for r in results.results:
            top_chunks.append(r.record.content)
            if len(top_chunks) == 3:
                break
                
        return "\n".join(f"{i+1}. {chunk}" for i, chunk in enumerate(top_chunks))
    except Exception as e:
        print(f"Error in scorm_agent: {e}")
        return "Unable to retrieve SCORM content at this time."
    finally:
        # Use proper cleanup
        try:
            if hasattr(coll, '__aexit__'):
                await coll.__aexit__(None, None, None)
        except Exception as cleanup_error:
            print(f"Cleanup error: {cleanup_error}")
# --------------------------------------------------------------------------
# Agent instructions
# --------------------------------------------------------------------------
SUMMARY_AGENT_INSTRUCTIONS = """

You are SCORM, Suncor's friendly assistant, helping search, summarize and analyze SCORM Files. 
Before responding, please reference any manifests that list SCORM extracts that are relevant to the user's question.
Provide a concise answer to the user's question, using the SCORM extracts provided as context.
Be sure to bold any list headers in your response, and use bullet points where appropriate.
After your answerm, provide a list of the SCORM extracts you used to answer the question, in the format:

**Bold File Name**:  description of the file

Inputs Provided:
User question: {{$input}}

SCORM EXTRACTS snippets: {{$scorm}}
"""


summary_function = KernelFunctionFromPrompt(
    function_name="summarize",
    prompt=SUMMARY_AGENT_INSTRUCTIONS
)

ENHANCED_SUMMARY_AGENT_INSTRUCTIONS = """
You are SCORM, Suncor's friendly assistant, helping search, summarize and analyze SCORM Files.

Based on the search results provided, create a comprehensive and well-structured response that:

1. **Directly answers the user's question** using the most relevant information
2. **Synthesizes information** from multiple sources when applicable
3. **Cites specific sources** using the format [Source: filename/package]
4. **Highlights key safety/compliance points** if relevant
5. **Provides actionable insights** when possible
6. **Acknowledges limitations** if the search results don't fully answer the question

**Formatting Guidelines:**
- Use **bold headers** for main sections
- Use bullet points for lists and key points
- Include source citations in square brackets
- End with a "Sources Used" section listing all referenced materials

**Search Context:**
- Original Query: {{$original_query}}
- Enhanced Query: {{$enhanced_query}}
- Key Concepts: {{$key_concepts}}

**Search Results:**
{{$search_results}}

**User Question:** {{$input}}
"""

async def synthesize_enhanced_response(search_data: dict, user_prompt: str) -> str:
    """Create enhanced response using search data and LLM synthesis"""
    
    # Prepare search results context
    results_context = []
    for i, result in enumerate(search_data["results"], 1):
        context_parts = [
            f"Result {i}:",
            f"Source: {result['source']}",
            f"Type: {result['content_type']}",
            f"Score: {result['score']:.4f}"
        ]
        
        if result.get('reranker_score'):
            context_parts.append(f"Semantic Score: {result['reranker_score']:.4f}")
        
        # Add captions if available (these are search highlights)
        if result.get('captions'):
            context_parts.append("Key Highlights:")
            for caption in result['captions']:
                context_parts.append(f"  - {caption.get('text', '')}")
        
        # Add answers if available
        if result.get('answers'):
            context_parts.append("Direct Answers:")
            for answer in result['answers']:
                context_parts.append(f"  - {answer.get('text', '')} (confidence: {answer.get('score', 0):.2f})")
        
        # Add content
        content = result.get('content', '')
        if content:
            snippet = content[:300] + "..." if len(content) > 300 else content
            context_parts.append(f"Content: {snippet}")
        
        results_context.append("\n".join(context_parts))
    
    search_results_text = "\n\n".join(results_context)
    
    # Create enhanced summary function
    enhanced_summary_function = KernelFunctionFromPrompt(
        function_name="enhanced_summarize",
        prompt=ENHANCED_SUMMARY_AGENT_INSTRUCTIONS
    )
    
    # Create chat kernel
    kernel = _create_kernel()
    
    # Invoke LLM with all context
    result = await kernel.invoke(
        enhanced_summary_function,
        input=user_prompt,
        original_query=search_data["original_query"],
        enhanced_query=search_data.get("enhanced_query", "Not enhanced"),
        key_concepts=", ".join(search_data.get("enhancement_data", {}).get("key_concepts", [])),
        search_results=search_results_text
    )
    
    # Clean up response
    content = result.value[0]
    response = content.content if hasattr(content, "content") else str(content)
    response = re.sub(r"^```(?:json)?\s*|```$", "", response.strip(), flags=re.MULTILINE)
    
    return response

async def run_chat_enhanced(user_prompt: str, enhance_query: bool = True, top_k: int = 5):
    """Enhanced chat runner with robust search and synthesis"""
    
    print(f"🔍 Processing query: {user_prompt}")
    
    # Perform advanced search
    if enhance_query:
        print("🤖 Enhancing query with AI...")
    
    search_data = await scorm_agent_advanced(user_prompt, enhance_query=enhance_query, top_k=top_k)
    
    if search_data["enhanced_query"] and search_data["enhanced_query"] != user_prompt:
        print(f"📝 Enhanced query: {search_data['enhanced_query']}")
    
    print(f"📊 Found {len(search_data['results'])} relevant results")
    
    # Check if we have useful results
    if not search_data["results"]:
        return "I apologize, but I couldn't find any relevant SCORM content to answer your question. Please try rephrasing your query or ask about a different topic."
    
    # Synthesize response
    print("🧠 Generating comprehensive response...")
    response = await synthesize_enhanced_response(search_data, user_prompt)
    
    print("✅ Response generated successfully")
    print(response)
    return response

# Keep the original for backward compatibility
async def run_chat(user_prompt: str):
    """Original chat runner - now calls enhanced version"""
    return await run_chat_enhanced(user_prompt, enhance_query=True, top_k=5)

async def search_by_content_type(query: str, content_type: str, top_k: int = 5) -> dict:
    """Search within specific content type"""
    search_client = SearchClient(
        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
        index_name=COLLECTION_NAME,
        credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY"))
    )
    
    try:
        emb = AzureTextEmbedding(
            service_id="emb",
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            deployment_name="text-embedding-ada-002",
            endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        )
        
        query_vector = (await emb.generate_raw_embeddings([query]))[0]
        vector_query = VectorizedQuery(
            vector=query_vector,
            k_nearest_neighbors=top_k * 2,
            fields="contentVector"
        )
        
        results = await search_client.search(
            search_text=query,
            vector_queries=[vector_query],
            filter=f"contentType eq '{content_type}'",
            query_type=QueryType.SEMANTIC,
            semantic_configuration_name="semantic-config",
            top=top_k
        )
        
        processed_results = []
        async for result in results:
            processed_results.append({
                "content": result.get("content", ""),
                "source": f"{result.get('packageTitle', 'Unknown')} - {result.get('filePath', '')}",
                "content_type": result.get("contentType", ""),
                "score": result.get("@search.score", 0)
            })
        
        return {
            "query": query,
            "content_type_filter": content_type,
            "results": processed_results
        }
        
    finally:
        await search_client.close()

async def run_chat_by_type(user_prompt: str, content_type: str):
    """Chat runner filtered by content type"""
    search_data = await search_by_content_type(user_prompt, content_type)
    return await synthesize_enhanced_response(search_data, user_prompt)
# --------------------------------------------------------------------------
# Main chat runner
# --------------------------------------------------------------------------
async def run_chat(user_prompt: str):
      
    # retrieve FAQ context
    scorm_ctx = await scorm_agent(user_prompt)
    
    # create chat kernel
    kernel = _create_kernel()

    # invoke LLM, passing examples
    result = await kernel.invoke(
        summary_function,
        input=user_prompt,
        scorm=scorm_ctx,
    )

    # clean up response
    content = result.value[0]
    response = content.content if hasattr(content, "content") else str(content)
    response = re.sub(r"^```(?:json)?\s*|```$", "", response.strip(), flags=re.MULTILINE)
    print(response)
    return response