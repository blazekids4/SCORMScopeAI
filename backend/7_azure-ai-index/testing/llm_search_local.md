# Azure AI Search Query Tool with LLM Enhancement

This tool allows you to query the indexed SCORM content using Azure AI Search with semantic search, vector similarity, and LLM-powered query enhancement and response synthesis.

## Prerequisites

### Environment Variables

Create a `.env` file with the following variables:

```env
# Azure Search Configuration
AZURE_SEARCH_ENDPOINT=https://your-search-service.search.windows.net
AZURE_SEARCH_KEY=your-search-admin-key
SEARCH_INDEX_NAME=SCORMScopeAI-scorm-content  # Optional, defaults to this value

# Azure OpenAI Configuration
AZURE_OPENAI_ENDPOINT=https://your-openai.openai.azure.com/
AZURE_OPENAI_API_KEY=your-openai-key
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-ada-002  # Optional
AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4o  # Optional, defaults to gpt-4o
AZURE_OPENAI_API_VERSION=2024-02-01  # Optional
```

### Required Packages

Install the necessary Python packages:

```bash
pip install azure-search-documents openai python-dotenv
```

## Usage

### Basic Command Structure

```bash
python llm_search_local.py [query] [options]
```

### Command Options

| Option         | Short | Description                                             | Default |
| -------------- | ----- | ------------------------------------------------------- | ------- |
| `--top`        | `-n`  | Number of results to return                             | 10      |
| `--package`    | `-p`  | Filter by specific package ID                           | None    |
| `--type`       | `-t`  | Filter by content type (text, pdf, image, audio, video) | None    |
| `--json`       |       | Output results as JSON                                  | False   |
| `--enhance`    |       | Use LLM to enhance query                                | False   |
| `--synthesize` |       | Use LLM to synthesize response                          | False   |
| `--chat`       |       | Enable both enhance and synthesize                      | False   |

## Examples

### Basic Search

Search for safety-related content:

```bash
python llm_search_local.py "workplace safety"
```

### Limit Results

Get top 5 results:

```bash
python llm_search_local.py "emergency procedures" -n 5
```

### Filter by Content Type

Search only PDF documents:

```bash
python llm_search_local.py "compliance training" -t pdf
```

Search only video content:

```bash
python llm_search_local.py "safety training" -t video
```

### Filter by Package

Search within a specific package:

```bash
python llm_search_local.py "hazard assessment" -p "package-123"
```

## LLM-Enhanced Features

### Query Enhancement (--enhance)

The LLM enhancement feature:

- Identifies key concepts and synonyms
- Expands abbreviations (e.g., "PPE" → "Personal Protective Equipment")
- Adds related safety/training terms
- Suggests alternative phrasings

Example:

```bash
python llm_search_local.py "PPE requirements" --enhance
```

Output:

```
🤖 Enhancing query with AI...
Enhanced to: "Personal Protective Equipment PPE requirements safety gear protective clothing equipment standards"
```

### Response Synthesis (--synthesize)

The synthesis feature:

- Creates natural language summaries from search results
- Cites sources properly using [Source N] format
- Provides structured, comprehensive answers
- Highlights key safety/compliance points

Example:

```bash
python llm_search_local.py "emergency evacuation" --synthesize
```

### Chat Mode (--chat)

Combines both enhancement and synthesis for the most conversational experience:

```bash
python llm_search_local.py "how to handle chemical spills" --chat
```

## Output Formats

### Standard Output

By default, results are displayed in a human-readable format:

```
Search Query: workplace safety
Results found: 10
================================================================================

1. Score: 0.8754
   Package: Safety Training Module 1
   File: modules/safety/workplace-safety.pdf
   Type: pdf
   Content: This module covers essential workplace safety procedures...

--------------------------------------------------------------------------------
```

### LLM-Synthesized Output

With `--synthesize` or `--chat`, you get an AI-generated summary first:

```
Search Query: chemical spill procedures
Enhanced Query: chemical spill procedures hazmat response cleanup containment emergency
Results found: 10
================================================================================

📋 AI-Generated Summary:
--------------------------------------------------------------------------------
Based on the search results, here's a comprehensive guide for handling chemical spills:

**Immediate Response Steps** [Source 1, Source 3]:
1. Alert personnel in the area and evacuate if necessary
2. Identify the spilled chemical and consult the Safety Data Sheet (SDS)
3. Use appropriate PPE including chemical-resistant gloves, goggles, and respirator

**Containment Procedures** [Source 2]:
- Use spill kits with absorbent materials appropriate for the chemical type
- Create barriers to prevent spread to drains or waterways
- Ventilate the area if safe to do so

**Cleanup and Disposal** [Source 4, Source 5]:
- Follow specific neutralization procedures for acids/bases
- Place contaminated materials in appropriate hazardous waste containers
- Document the incident and notify EHS department

**Key Safety Considerations**:
- Never attempt cleanup without proper training and PPE [Source 1]
- Some chemicals require specialized response teams [Source 3]
- Always prioritize personal safety over property protection

================================================================================

📚 Source Documents:
--------------------------------------------------------------------------------
[Results listed below...]
```

### JSON Output

With the `--json` flag:

```bash
python llm_search_local.py "safety regulations" --json > results.json
```

Output structure:

```json
{
  "query": "safety regulations",
  "enhanced_query": "safety regulations compliance standards OSHA requirements policies procedures",
  "results": [
    {
      "@search.score": 0.875,
      "id": "abc123",
      "packageId": "safety-module-1",
      "packageTitle": "Safety Training Module 1",
      "contentType": "pdf",
      "filePath": "modules/safety/regulations.pdf",
      "content": "This document covers safety regulations and compliance requirements..."
    }
  ],
  "count": 10
}
```

## Combined Options

Search for PDF compliance documents with AI enhancement:

```bash
python llm_search_local.py "compliance" -t pdf -n 20 --enhance
```

Get synthesized response for video content:

```bash
python llm_search_local.py "forklift operation" -t video --synthesize
```

Full chat experience with JSON output:

```bash
python llm_search_local.py "emergency procedures" --chat --json
```

## Search Features

The search tool utilizes:

- **Semantic Search**: Understanding the meaning and context of queries
- **Vector Similarity**: Finding related content based on embeddings
- **Hybrid Search**: Combining keyword and vector search for best results
- **LLM Query Enhancement**: Intelligently expanding queries for better results
- **AI Response Synthesis**: Creating comprehensive answers from multiple sources
- **Faceted Search**: Filtering by content type, package, and other attributes

## Troubleshooting

### Common Issues

1. **No results found**

   - Verify the index name in your `.env` file
   - Ensure the indexing process has completed
   - Try using `--enhance` for better query expansion

2. **Authentication errors**

   - Check your Azure Search and OpenAI keys
   - Verify the endpoint URLs are correct
   - Ensure the chat deployment name matches your Azure OpenAI deployment

3. **LLM errors**

   - Verify `AZURE_OPENAI_CHAT_DEPLOYMENT` is set correctly
   - Check that your deployment supports the `response_format` parameter
   - Ensure you have quota available for the chat model

4. **Rate limiting**
   - The tool includes automatic retry logic for rate limits
   - If persistent, reduce query frequency

### Debug Mode

Enable verbose logging:

```bash
export AZURE_LOG_LEVEL=DEBUG
python llm_search_local.py "your query"
```

## Advanced Usage

### Batch Queries with Enhancement

Process multiple queries with LLM enhancement:

```bash
while IFS= read -r query; do
  echo "Processing: $query"
  python llm_search_local.py "$query" --enhance --json >> batch_results.jsonl
done < queries.txt
```

### Integration Example

Use in a Python script:

```python
import subprocess
import json

def search_with_ai(query, use_chat=True, num_results=10):
    """Search with optional AI enhancement and synthesis"""
    cmd = ["python", "llm_search_local.py", query, "-n", str(num_results), "--json"]

    if use_chat:
        cmd.append("--chat")

    result = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(result.stdout)

# Example usage
results = search_with_ai("safety procedures", use_chat=True)
print(f"Enhanced query: {results.get('enhanced_query', results['query'])}")
print(f"Found {results['count']} results")
```

### Custom Prompts

For advanced users, you can modify the prompts in the source code:

- Query enhancement prompt in `enhance_query_with_llm()`
- Response synthesis prompt in `synthesize_response_with_llm()`

## Performance Tips

1. **Use `--enhance` selectively** - It adds an LLM call which increases latency
2. **Use `--synthesize` for complex queries** - Best for questions requiring comprehensive answers
3. **Cache enhanced queries** - Store enhanced versions of common queries
4. **Batch processing** - Use JSON output for efficient batch processing

## API Rate Limits

The tool respects Azure OpenAI rate limits:

- Embedding API: Used for every search
- Chat API: Used only with `--enhance`, `--synthesize`, or `--chat` flags
- Automatic retry with exponential backoff for rate limit errors
