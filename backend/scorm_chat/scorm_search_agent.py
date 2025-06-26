import asyncio
import os
import re
import json
from typing import Optional, List
from pydantic import BaseModel
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureTextEmbedding
from azure.search.documents.aio import SearchClient
from azure.search.documents.models import (
    VectorizedQuery,
    QueryType,
    QueryCaptionType,
    QueryAnswerType
)
from azure.core.credentials import AzureKeyCredential
from semantic_kernel.functions import KernelFunctionFromPrompt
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

COLLECTION_NAME = "SCORMScopeAI-scorm-content"

# Use the better deployment (assuming deployment 2 is better)
chat_completion_service = AzureChatCompletion(
    deployment_name= os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME2"),
    api_key= os.getenv("AZURE_OPENAI_API_KEY"),
    endpoint= os.getenv("AZURE_OPENAI_ENDPOINT"),
    service_id="aoai-chat"
)

# --------------------------------------------------------------------------
# Helper to create a kernel with Azure Chat Completion
# --------------------------------------------------------------------------
def _create_kernel() -> Kernel:
    kernel = Kernel()
    kernel.add_service(chat_completion_service)
    return kernel

print("AOAI endpoint:", os.getenv("AZURE_OPENAI_ENDPOINT"))
print("AOAI key set? ", bool(os.getenv("AZURE_OPENAI_API_KEY")))

# --------------------------------------------------------------------------
# Content Type Detection
# --------------------------------------------------------------------------
def detect_content_types_from_query(query: str) -> List[str]:
    """Detect what content types the user is asking about"""
    content_type_keywords = {
        'pdf': ['pdf', 'document', 'manual', 'guide', 'procedure', 'policy'],
        'text': ['text', 'content', 'information', 'description'],
        'image': ['image', 'picture', 'diagram', 'chart', 'visual', 'graphic'],
        'audio': ['audio', 'sound', 'recording', 'speech', 'voice'],
        'video': ['video', 'footage', 'clip', 'recording', 'visual'],
        'html': ['webpage', 'html', 'interactive', 'lesson', 'module']
    }
    
    query_lower = query.lower()
    detected_types = []
    
    for content_type, keywords in content_type_keywords.items():
        if any(keyword in query_lower for keyword in keywords):
            detected_types.append(content_type)
    
    return detected_types

# --------------------------------------------------------------------------
# Enhanced Query Processing
# --------------------------------------------------------------------------
async def enhance_query_with_llm(query: str) -> dict:
    """Use LLM to enhance and expand the user's query"""
    kernel = _create_kernel()
    
    enhancement_prompt = """Given the user's search query for industrial training content, enhance it by:
1. Identifying key concepts and synonyms
2. Expanding abbreviations and technical terms
3. Adding related safety/training terms
4. Suggesting alternative phrasings

User Query: "{{$query}}"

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
        result = await kernel.invoke(enhancement_function, query=query)
        content = result.value[0].content if hasattr(result.value[0], "content") else str(result.value[0])
        # Clean and parse JSON
        content = re.sub(r"^```(?:json)?\s*|```$", "", content.strip(), flags=re.MULTILINE)
        return json.loads(content)
    except Exception as e:
        print(f"Query enhancement failed: {e}")
        return {"enhanced_query": query, "key_concepts": [], "search_terms": []}

# --------------------------------------------------------------------------
# Comprehensive Search Agent
# --------------------------------------------------------------------------
async def scorm_agent_comprehensive(
    query: str, 
    enhance_query: bool = True, 
    max_results: int = 20,
    specific_content_types: Optional[List[str]] = None
) -> dict:
    """Enhanced SCORM agent with comprehensive search coverage"""
    
    # Enhance query if requested
    enhancement_data = {}
    search_query = query
    if enhance_query:
        enhancement_data = await enhance_query_with_llm(query)
        search_query = enhancement_data.get("enhanced_query", query)
    
    # Detect content types from query if not specified
    if specific_content_types is None:
        specific_content_types = detect_content_types_from_query(query)
    
    # Set up embeddings
    emb = AzureTextEmbedding(
        service_id="emb",
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        deployment_name="text-embedding-ada-002",
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    )
    
    # Create search client
    search_client = SearchClient(
        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
        index_name=COLLECTION_NAME,
        credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY"))
    )
    
    try:
        # Generate embedding for vector search
        query_vector = (await emb.generate_raw_embeddings([search_query]))[0]
        
        # Create vector query with higher k for comprehensive coverage
        vector_query = VectorizedQuery(
            vector=query_vector,
            k_nearest_neighbors=max_results * 3,  # Get many more candidates
            fields="contentVector"
        )
        
        # Build filter for content types if specified
        filter_clause = None
        if specific_content_types:
            type_filters = [f"contentType eq '{ct}'" for ct in specific_content_types]
            filter_clause = " or ".join(type_filters)
            print(f"🔍 Filtering by content types: {specific_content_types}")
        else:
            print("🔍 Searching all content types")
        
        # Perform comprehensive hybrid search
        search_params = {
            "search_text": search_query,
            "vector_queries": [vector_query],
            "query_type": QueryType.SEMANTIC,
            "semantic_configuration_name": "semantic-config",
            "query_caption": QueryCaptionType.EXTRACTIVE,
            "query_answer": QueryAnswerType.EXTRACTIVE,
            "top": max_results,
            "select": [
                "id", "packageId", "packageTitle", "filePath", 
                "contentType", "content", "chunkIndex", "totalChunks"
            ],
            "include_total_count": True
        }
        
        # Add filter if we have content types
        if filter_clause:
            search_params["filter"] = filter_clause
        
        results = await search_client.search(**search_params)
        
        # Process results with enhanced metadata
        processed_results = []
        total_count = 0
        
        async for result in results:
            if hasattr(results, 'get_count'):
                total_count = await results.get_count()
            
            processed_result = {
                "content": result.get("content", ""),
                "source": f"{result.get('packageTitle', 'Unknown')} - {result.get('filePath', '')}",
                "content_type": result.get("contentType", ""),
                "package_id": result.get("packageId", ""),
                "file_path": result.get("filePath", ""),
                "chunk_info": f"{result.get('chunkIndex', 0) + 1}/{result.get('totalChunks', 1)}",
                "score": result.get("@search.score", 0),
                "reranker_score": result.get("@search.reranker_score"),
                "captions": result.get("@search.captions", []),
                "answers": result.get("@search.answers", [])
            }
            processed_results.append(processed_result)
        
        # Sort by relevance (combination of scores)
        processed_results.sort(key=lambda x: (
            x.get("reranker_score", 0) * 0.7 + 
            x.get("score", 0) * 0.3
        ), reverse=True)
        
        return {
            "original_query": query,
            "enhanced_query": search_query if enhance_query else None,
            "enhancement_data": enhancement_data,
            "results": processed_results,
            "total_matches": total_count,
            "content_types_searched": specific_content_types or "all",
            "search_strategy": "comprehensive_hybrid"
        }
        
    except Exception as e:
        print(f"Error in comprehensive scorm_agent: {e}")
        return {
            "original_query": query,
            "enhanced_query": None,
            "enhancement_data": {},
            "results": [],
            "total_matches": 0,
            "content_types_searched": specific_content_types or "all",
            "search_strategy": "error"
        }
    finally:
        await search_client.close()

# --------------------------------------------------------------------------
# Multi-strategy search for maximum coverage
# --------------------------------------------------------------------------
async def scorm_agent_multi_strategy(
    query: str,
    enhance_query: bool = True,
    max_results_per_strategy: int = 10
) -> dict:
    """Use multiple search strategies to ensure comprehensive coverage"""
    
    print("🔍 Executing multi-strategy search...")
    
    # Strategy 1: Comprehensive search (all content types)
    strategy1_results = await scorm_agent_comprehensive(
        query, enhance_query, max_results_per_strategy * 2
    )
    
    # Strategy 2: Content-type specific searches
    detected_types = detect_content_types_from_query(query)
    strategy2_results = []
    
    if detected_types:
        for content_type in detected_types:
            type_results = await scorm_agent_comprehensive(
                query, False, max_results_per_strategy, [content_type]
            )
            strategy2_results.extend(type_results["results"])
    
    # Strategy 3: Pure text search for different perspective
    search_client = SearchClient(
        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
        index_name=COLLECTION_NAME,
        credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY"))
    )
    
    strategy3_results = []
    try:
        text_results = await search_client.search(
            search_text=query,
            query_type=QueryType.FULL,
            top=max_results_per_strategy,
            select=[
                "id", "packageId", "packageTitle", "filePath", 
                "contentType", "content", "chunkIndex", "totalChunks"
            ]
        )
        
        async for result in text_results:
            strategy3_results.append({
                "content": result.get("content", ""),
                "source": f"{result.get('packageTitle', 'Unknown')} - {result.get('filePath', '')}",
                "content_type": result.get("contentType", ""),
                "score": result.get("@search.score", 0),
                "strategy": "text_only"
            })
    
    except Exception as e:
        print(f"Text-only search failed: {e}")
    finally:
        await search_client.close()
    
    # Combine and deduplicate results
    all_results = strategy1_results["results"] + strategy2_results + strategy3_results
    
    # Deduplicate by content similarity
    seen_content = set()
    deduplicated = []
    
    for result in all_results:
        # Use combination of source and content snippet as dedup key
        dedup_key = f"{result['source']}_{result['content'][:100]}"
        
        if dedup_key not in seen_content:
            seen_content.add(dedup_key)
            deduplicated.append(result)
    
    # Limit final results
    final_results = deduplicated[:max_results_per_strategy * 2]
    
    return {
        "original_query": query,
        "enhanced_query": strategy1_results.get("enhanced_query"),
        "enhancement_data": strategy1_results.get("enhancement_data", {}),
        "results": final_results,
        "total_matches": len(all_results),
        "deduplicated_count": len(deduplicated),
        "content_types_detected": detected_types,
        "search_strategy": "multi_strategy"
    }

# --------------------------------------------------------------------------
# Enhanced Response Synthesis
# --------------------------------------------------------------------------
ENHANCED_SUMMARY_AGENT_INSTRUCTIONS = """
You are SCORM, SCORMScopeAI's friendly assistant, helping search, summarize and analyze SCORM Files.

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
        
        # Add captions if available
        if result.get('captions'):
            context_parts.append("Key Highlights:")
            for caption in result['captions']:
                caption_text = getattr(caption, 'text', '') if hasattr(caption, 'text') else str(caption)
                context_parts.append(f"  - {caption_text}")
        
        # Add answers if available
        if result.get('answers'):
            context_parts.append("Direct Answers:")
            for answer in result['answers']:
                answer_text = getattr(answer, 'text', '') if hasattr(answer, 'text') else str(answer)
                answer_score = getattr(answer, 'score', 0) if hasattr(answer, 'score') else 0
                context_parts.append(f"  - {answer_text} (confidence: {answer_score:.2f})")
        
        # Add content
        content = result.get('content', '')
        if content:
            snippet = content[:400] + "..." if len(content) > 400 else content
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
    
    try:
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
        
    except Exception as e:
        print(f"Error in synthesize_enhanced_response: {e}")
        # Fallback to simple response if synthesis fails
        simple_response = f"Based on the search results for '{user_prompt}', I found {len(search_data['results'])} relevant sources:\n\n"
        for i, result in enumerate(search_data["results"], 1):
            content_snippet = result.get('content', '')[:200] + "..." if len(result.get('content', '')) > 200 else result.get('content', '')
            simple_response += f"{i}. {result['source']}\n   {content_snippet}\n\n"
        return simple_response

# --------------------------------------------------------------------------
# Main Chat Functions (Streamlined)
# --------------------------------------------------------------------------
async def run_chat(
    user_prompt: str, 
    enhance_query: bool = True, 
    search_strategy: str = "comprehensive",  # "comprehensive" or "multi_strategy"
    max_results: int = 15,
    specific_content_types: Optional[List[str]] = None
):
    """Main chat runner with comprehensive search strategies"""
    
    print(f"🔍 Processing query: {user_prompt}")
    print(f"📊 Search strategy: {search_strategy}")
    
    # Choose search strategy
    if search_strategy == "multi_strategy":
        search_data = await scorm_agent_multi_strategy(user_prompt, enhance_query, max_results // 2)
    else:
        search_data = await scorm_agent_comprehensive(
            user_prompt, enhance_query, max_results, specific_content_types
        )
    
    if search_data.get("enhanced_query") and search_data["enhanced_query"] != user_prompt:
        print(f"📝 Enhanced query: {search_data['enhanced_query']}")
    
    print(f"📊 Found {len(search_data['results'])} relevant results")
    if search_data.get("total_matches"):
        print(f"📊 Total matches in index: {search_data['total_matches']}")
    
    # Check if we have useful results
    if not search_data["results"]:
        return "I apologize, but I couldn't find any relevant SCORM content to answer your question. Please try rephrasing your query or ask about a different topic."
    
    # Synthesize response
    print("🧠 Generating comprehensive response...")
    response = await synthesize_enhanced_response(search_data, user_prompt)
    
    print("✅ Response generated successfully")
    return response

# --------------------------------------------------------------------------
# Convenience Functions
# --------------------------------------------------------------------------
async def run_chat_all_content(user_prompt: str):
    """Search all content types comprehensively"""
    return await run_chat(user_prompt, search_strategy="comprehensive", max_results=20)

async def run_chat_specific_types(user_prompt: str, content_types: List[str]):
    """Search specific content types"""
    return await run_chat(
        user_prompt, 
        search_strategy="comprehensive", 
        max_results=15,
        specific_content_types=content_types
    )

async def run_chat_maximum_coverage(user_prompt: str):
    """Use multi-strategy search for maximum coverage"""
    return await run_chat(user_prompt, search_strategy="multi_strategy", max_results=25)

# Simple mode for backwards compatibility
async def run_chat_simple(user_prompt: str):
    """Simple chat runner without query enhancement"""
    return await run_chat(user_prompt, enhance_query=False, max_results=10)