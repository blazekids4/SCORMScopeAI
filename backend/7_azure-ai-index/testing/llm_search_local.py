import os
import json
import argparse
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.models import (
    VectorizedQuery,
    QueryType,
    QueryCaptionType,
    QueryAnswerType
)
from openai import AzureOpenAI

# Load environment
load_dotenv()

# Configuration
SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
SEARCH_INDEX_NAME = os.getenv("SEARCH_INDEX_NAME", "SCORMScopeAI-scorm-content")

AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002")
AZURE_OPENAI_CHAT_DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4o")  # Add chat model
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

# Initialize clients
search_credential = AzureKeyCredential(SEARCH_KEY)
search_client = SearchClient(
    endpoint=SEARCH_ENDPOINT, 
    index_name=SEARCH_INDEX_NAME, 
    credential=search_credential
)

openai_client = AzureOpenAI(
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
    api_key=AZURE_OPENAI_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION
)


def enhance_query_with_llm(user_query: str) -> Dict[str, Any]:
    """Use LLM to enhance and expand the user's query"""
    
    prompt = f"""Given the user's search query for a training content database, enhance it by:
1. Identifying key concepts and synonyms
2. Expanding abbreviations
3. Adding related safety/training terms
4. Suggesting alternative phrasings

User Query: "{user_query}"

Provide a JSON response with:
- enhanced_query: The improved search query
- key_concepts: List of important concepts
- filters: Suggested filters (content_type, topics)
"""

    response = openai_client.chat.completions.create(
        model=AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
        messages=[
            {"role": "system", "content": "You are a search query enhancement assistant for industrial training content."},
            {"role": "user", "content": prompt}
        ],
        response_format={"type": "json_object"},
        temperature=0.3
    )
    
    return json.loads(response.choices[0].message.content)


def synthesize_response_with_llm(query: str, search_results: List[Dict], use_summary: bool = True) -> str:
    """Use LLM to synthesize a natural language response from search results"""
    
    # Prepare context from search results
    context_parts = []
    for i, result in enumerate(search_results[:5]):  # Use top 5 results
        context_parts.append(f"""
Source {i+1}: {result.get('packageTitle', 'Unknown Package')} - {result.get('filePath', '')}
Type: {result.get('contentType', 'unknown')}
Content: {result.get('content', '')[:500]}...
""")
    
    context = "\n".join(context_parts)
    
    if use_summary:
        prompt = f"""Based on the search results below, provide a comprehensive answer to the user's query.
Synthesize the information from multiple sources and cite them as [Source N].
If the results don't fully answer the query, acknowledge what's missing.

User Query: "{query}"

Search Results:
{context}

Provide a clear, structured response that:
1. Directly answers the query
2. Cites specific sources
3. Highlights key safety/compliance points if relevant
4. Suggests related topics if appropriate
"""
    else:
        prompt = f"""List the key findings from these search results for the query: "{query}"
        
{context}

Format as bullet points with source citations."""

    response = openai_client.chat.completions.create(
        model=AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
        messages=[
            {"role": "system", "content": "You are a helpful assistant specializing in industrial training and safety content. Always cite your sources."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
        max_tokens=1000
    )
    
    return response.choices[0].message.content


def generate_query_embedding(query: str) -> List[float]:
    """Generate embedding for search query"""
    response = openai_client.embeddings.create(
        model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME,
        input=query
    )
    return response.data[0].embedding


def search_hybrid(
    query: str,
    enhanced_query: Optional[str] = None,
    top: int = 10,
    filters: Optional[str] = None,
    select_fields: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Perform hybrid search (text + vector)"""
    
    # Use enhanced query if provided
    search_query = enhanced_query or query
    
    # Generate embedding for vector search
    query_vector = generate_query_embedding(search_query)
    
    # Create vector query
    vector_query = VectorizedQuery(
        vector=query_vector,
        k_nearest_neighbors=top,
        fields="contentVector"
    )
    
    # Default fields to select
    if not select_fields:
        select_fields = [
            "id", "packageId", "packageTitle", "filePath", 
            "contentType", "content", "chunkIndex", "totalChunks"
        ]
    
    # Perform search
    results = search_client.search(
        search_text=search_query,
        vector_queries=[vector_query],
        query_type=QueryType.SEMANTIC,
        semantic_configuration_name="semantic-config",
        query_caption=QueryCaptionType.EXTRACTIVE,
        query_answer=QueryAnswerType.EXTRACTIVE,
        top=top,
        filter=filters,
        select=select_fields
    )
    
    return {
        "query": query,
        "enhanced_query": enhanced_query,
        "results": list(results),
        "count": results.get_count() if results.get_count() else "unknown"
    }


def search_by_package(query: str, package_id: str, top: int = 10) -> Dict[str, Any]:
    """Search within a specific package"""
    filter_expr = f"packageId eq '{package_id}'"
    return search_hybrid(query, top=top, filters=filter_expr)

def search_with_exclusions(query: str, exclude_extensions: List[str], top: int = 10) -> Dict[str, Any]:
    """Search with file extension exclusions"""
    # Build filter expression to exclude certain file extensions
    exclusion_filters = []
    for ext in exclude_extensions:
        # Ensure extension starts with dot
        if not ext.startswith('.'):
            ext = f'.{ext}'
        exclusion_filters.append(f"fileExtension ne '{ext}'")
    
    filter_expr = " and ".join(exclusion_filters) if exclusion_filters else None
    return search_hybrid(query, top=top, filters=filter_expr)

def search_by_content_type_with_exclusions(query: str, content_type: str, exclude_extensions: List[str], top: int = 10) -> Dict[str, Any]:
    """Search within a specific content type while excluding certain file extensions"""
    filters = [f"contentType eq '{content_type}'"]
    
    for ext in exclude_extensions:
        if not ext.startswith('.'):
            ext = f'.{ext}'
        filters.append(f"fileExtension ne '{ext}'")
    
    filter_expr = " and ".join(filters)
    return search_hybrid(query, top=top, filters=filter_expr)

def search_by_content_type(query: str, content_type: str, top: int = 10) -> Dict[str, Any]:
    """Search within a specific content type"""
    filter_expr = f"contentType eq '{content_type}'"
    return search_hybrid(query, top=top, filters=filter_expr)


def format_search_results(results: Dict[str, Any], use_llm_response: bool = False) -> None:
    """Pretty print search results with optional LLM synthesis"""
    print(f"\nSearch Query: {results['query']}")
    if results.get('enhanced_query') and results['enhanced_query'] != results['query']:
        print(f"Enhanced Query: {results['enhanced_query']}")
    print(f"Results found: {results['count']}")
    print("=" * 80)
    
    if use_llm_response and results['results']:
        # Generate synthesized response
        print("\n📋 AI-Generated Summary:")
        print("-" * 80)
        synthesis = synthesize_response_with_llm(results['query'], results['results'])
        print(synthesis)
        print("\n" + "=" * 80)
        print("\n📚 Source Documents:")
        print("-" * 80)
    
    for i, result in enumerate(results['results'], 1):
        print(f"\n{i}. Score: {result['@search.score']:.4f}")
        
        if '@search.reranker_score' in result:
            print(f"   Reranker Score: {result['@search.reranker_score']:.4f}")
            
        print(f"   Package: {result.get('packageTitle', result.get('packageId', 'N/A'))}")
        print(f"   File: {result.get('filePath', 'N/A')}")
        print(f"   Type: {result.get('contentType', 'N/A')}")
        
        # Show captions if available
        if '@search.captions' in result:
            print("   Captions:")
            for caption in result['@search.captions']:
                print(f"   - {caption.text}")
                
        # Show answers if available
        if '@search.answers' in result:
            print("   Answers:")
            for answer in result['@search.answers']:
                print(f"   - {answer.text} (score: {answer.score:.4f})")
                
        # Show content snippet
        content = result.get('content', '')
        if content:
            snippet = content[:200] + "..." if len(content) > 200 else content
            print(f"   Content: {snippet}")
            
        print("-" * 80)


def main():
    parser = argparse.ArgumentParser(description="Search SCORM content in Azure AI Search")
    parser.add_argument("query", help="Search query")
    parser.add_argument("-n", "--top", type=int, default=10, help="Number of results to return")
    parser.add_argument("-p", "--package", help="Filter by package ID")
    parser.add_argument("-t", "--type", choices=["text", "pdf", "image", "audio", "video"], 
                       help="Filter by content type")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--enhance", action="store_true", help="Use LLM to enhance query")
    parser.add_argument("--synthesize", action="store_true", help="Use LLM to synthesize response")
    parser.add_argument("--chat", action="store_true", help="Enable both enhance and synthesize")
    parser.add_argument("--exclude", nargs='+', help="Exclude file extensions (e.g., js html css)")
    
    args = parser.parse_args()
    
    # Enable both features with --chat
    if args.chat:
        args.enhance = True
        args.synthesize = True
    
    # Enhance query if requested
    enhanced_query = None
    if args.enhance:
        print("🤖 Enhancing query with AI...")
        enhancement = enhance_query_with_llm(args.query)
        enhanced_query = enhancement.get('enhanced_query', args.query)
        if enhanced_query != args.query:
            print(f"Enhanced to: \"{enhanced_query}\"")
    
    # Perform search
    if args.exclude:
        if args.type:
            results = search_by_content_type_with_exclusions(
                args.query, args.type, args.exclude, top=args.top
            )
        else:
            results = search_with_exclusions(
                args.query, args.exclude, top=args.top
            )
    elif args.package:
        results = search_by_package(args.query, args.package, top=args.top)
    elif args.type:
        results = search_by_content_type(args.query, args.type, top=args.top)
    else:
        results = search_hybrid(args.query, enhanced_query=enhanced_query, top=args.top)
    
    # Display results
    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        format_search_results(results, use_llm_response=args.synthesize)


if __name__ == "__main__":
    main()