# SCORM Search Agent

A sophisticated AI-powered search and chat system for SCORM (Sharable Content Object Reference Model) training content. This system combines hybrid search capabilities with large language model (LLM) synthesis to provide comprehensive, contextual responses about industrial training materials.

## Overview

The SCORM Search Agent leverages Azure AI Search, Azure OpenAI, and Semantic Kernel to deliver advanced search capabilities including:

- **Query Enhancement**: AI-powered query expansion and refinement
- **Hybrid Search**: Combines text search with vector similarity search
- **Semantic Ranking**: Uses Azure's semantic search for better relevance
- **LLM Synthesis**: Generates comprehensive responses from multiple sources
- **Source Attribution**: Tracks and cites specific training materials

## Architecture

```
User Query
    ↓
Query Enhancement (LLM)
    ↓
Hybrid Search (Text + Vector)
    ↓
Semantic Ranking & Filtering
    ↓
Response Synthesis (LLM)
    ↓
Formatted Response with Citations
```

## Key Features

### 1. Enhanced Query Processing

- Expands abbreviations and technical terms
- Identifies key concepts and synonyms
- Adds related safety/training terminology
- Suggests alternative phrasings

### 2. Advanced Search Capabilities

- **Hybrid Search**: Combines keyword and semantic search
- **Vector Search**: Uses text-embedding-ada-002 for semantic similarity
- **Semantic Ranking**: Leverages Azure's semantic configuration
- **Content Filtering**: Search by content type (text, PDF, image, audio, video)
- **Smart Captions**: Extractive highlights from search results

### 3. Intelligent Response Synthesis

- Synthesizes information from multiple sources
- Provides structured, formatted responses
- Includes proper source citations
- Highlights safety and compliance points
- Acknowledges limitations when information is incomplete

## Functions

### Core Functions

#### `run_chat(user_prompt, enhance_query=True, top_k=5)`

Main entry point for the chat system.

**Parameters:**

- `user_prompt` (str): User's question or search query
- `enhance_query` (bool): Whether to enhance the query with AI (default: True)
- `top_k` (int): Maximum number of results to return (default: 5)

**Returns:** Formatted response string with citations

#### `enhance_query_with_llm(query)`

Enhances user queries using AI to improve search effectiveness.

**Returns:** Dictionary with enhanced query, key concepts, and search terms

#### `scorm_agent_advanced(query, enhance_query=True, top_k=5)`

Performs advanced hybrid search with semantic features.

**Returns:** Dictionary containing search results and metadata

#### `synthesize_enhanced_response(search_data, user_prompt)`

Creates comprehensive responses using LLM synthesis of search results.

**Returns:** Formatted response string

### Utility Functions

#### `run_chat_simple(user_prompt)`

Simplified chat runner without query enhancement for faster responses.

#### `run_chat_by_type(user_prompt, content_type)`

Chat runner filtered by specific content type (e.g., "pdf", "video").

#### `search_by_content_type(query, content_type, top_k=5)`

Search within specific content types only.

## Configuration

### Required Environment Variables

```bash
AZURE_OPENAI_ENDPOINT=your_azure_openai_endpoint
AZURE_OPENAI_API_KEY=your_azure_openai_api_key
AZURE_OPENAI_CHAT_DEPLOYMENT_NAME2=your_chat_deployment_name
AZURE_SEARCH_ENDPOINT=your_azure_search_endpoint
AZURE_SEARCH_KEY=your_azure_search_key
```

### Azure Search Index Requirements

The system expects an Azure AI Search index with the following fields:

- `id` (key field)
- `packageId`, `packageTitle` (package metadata)
- `filePath`, `contentType` (file information)
- `content` (searchable text content)
- `contentVector` (vector field for semantic search)
- `chunkIndex`, `totalChunks` (chunking information)

## Usage Examples

### Basic Usage

```python
import scorm_chat.scorm_search_agent as agent

# Enhanced search with AI query improvement
response = await agent.run_chat("What are the safety protocols for confined spaces?")

# Simple search without query enhancement
response = await agent.run_chat_simple("safety protocols")

# Search within specific content type
response = await agent.run_chat_by_type("evacuation procedures", "pdf")
```

### Advanced Usage

```python
# Custom parameters
response = await agent.run_chat(
    user_prompt="lockout tagout procedures",
    enhance_query=True,
    top_k=10
)

# Direct search by content type
search_results = await agent.search_by_content_type(
    query="fire safety",
    content_type="video",
    top_k=5
)
```

### API Integration

```python
# FastAPI endpoint usage
@app.post("/scorm")
async def get_scorm_info(request: Request):
    data = await request.json()
    prompt = data.get("prompt")

    # Optional parameters
    enhance_query = data.get("enhance_query", True)
    top_k = data.get("top_k", 5)
    content_type = data.get("content_type")

    if content_type:
        answer = await scorm_search_agent.run_chat_by_type(prompt, content_type)
    else:
        answer = await scorm_search_agent.run_chat(prompt, enhance_query=enhance_query, top_k=top_k)

    return {"response": answer}
```

## Response Format

Responses are formatted with:

- **Bold headers** for main sections
- **Bullet points** for lists and key information
- **Source citations** in [Source: filename/package] format
- **Sources Used** section listing all referenced materials

Example response:

```
**Key Safety Protocols:**

- **Isolation and Life-Protecting Equipment:**
  - Verify isolation before work begins [Source: Safety Manual - isolation_procedures.pdf]
  - Use appropriate life-protecting equipment for the task

- **Personal Protective Equipment:**
  - Hard hat, coveralls with reflective stripes
  - Safety gloves and documentation review

**Sources Used:**
- Safety Manual - isolation_procedures.pdf
- PPE Guidelines - equipment_standards.pdf
- Training Video - safety_protocols.mp4
```

## Performance Features

- **Caching**: Embedding generation is optimized for repeated queries
- **Connection Pooling**: Efficient Azure Search client management
- **Error Handling**: Graceful degradation when services are unavailable
- **Async Operations**: Non-blocking operations for better performance

## Monitoring and Debugging

The system includes comprehensive logging:

```
🔍 Processing query: What are the safety protocols?
🤖 Enhancing query with AI...
📝 Enhanced query: safety protocols procedures industrial workplace hazards
📊 Found 5 relevant results
🧠 Generating comprehensive response...
✅ Response generated successfully
```

## Dependencies

- `semantic_kernel`: Microsoft Semantic Kernel for AI orchestration
- `azure-search-documents`: Azure AI Search client
- `azure-identity`: Azure authentication
- `pydantic`: Data validation and modeling
- `dotenv`: Environment variable management

## Best Practices

1. **Query Enhancement**: Enable for complex or ambiguous queries
2. **Content Type Filtering**: Use when searching for specific media types
3. **Result Limiting**: Adjust `top_k` based on response time requirements
4. **Error Handling**: Always handle cases where no results are found
5. **Source Verification**: Review citations in responses for accuracy

## Troubleshooting

### Common Issues

1. **Field Name Errors**: Ensure index schema matches data model
2. **Vector Field Missing**: Verify `contentVector` field exists in index
3. **Semantic Config**: Confirm `semantic-config` is properly configured
4. **Rate Limiting**: Monitor Azure OpenAI usage limits
5. **Connection Errors**: Check network connectivity to Azure services

### Debug Mode

Set environment variable for verbose logging:

```bash
SEMANTIC_KERNEL_LOG_LEVEL=DEBUG
```

## Contributing

When modifying the search agent:

1. Maintain backward compatibility with existing API
2. Add comprehensive error handling
3. Update tests for new functionality
4. Document any new environment variables
5. Test with various query types and content

## Version History

- **v2.0**: Enhanced search with hybrid capabilities, semantic ranking
- **v1.5**: Added content type filtering and query enhancement
- **v1.0**: Basic vector search with LLM synthesis
