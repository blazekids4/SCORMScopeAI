# Azure AI Search Index Creator

## Summary

The Azure AI Search Index Creator is a sophisticated Python script that creates and manages optimized hybrid search indices for SCORM content in Azure AI Search. It designs a comprehensive index schema that supports traditional keyword search, semantic search, and vector search capabilities, enabling advanced AI-powered search experiences across all types of SCORM content including text, PDFs, images, audio, and video.

## Value Proposition

- **Hybrid Search Architecture**: Combines keyword, semantic, and vector search for optimal relevance
- **Comprehensive Schema**: Designed specifically for SCORM content with specialized fields for all media types
- **Vector Search Ready**: Built-in support for text-embedding-ada-002 embeddings (1536 dimensions)
- **Semantic Search Integration**: Azure's cognitive semantic search capabilities enabled
- **Optimized Performance**: Custom scoring profiles and search configurations for educational content
- **Flexible Metadata**: Comprehensive field structure supporting all SCORM processing pipeline outputs
- **Production Ready**: Includes index management, statistics, and optimization features

## Azure Services Used

- **Azure AI Search**: Advanced search service with hybrid search capabilities
- **Azure Cognitive Search**: Semantic search and AI-powered ranking
- **Vector Search**: High-dimensional vector similarity search with HNSW algorithm

## Architecture

The index creator follows a sophisticated design pattern:

1. **Schema Definition**: Comprehensive field structure for all SCORM content types
2. **Vector Configuration**: HNSW algorithm setup for efficient vector search
3. **Semantic Configuration**: Cognitive search setup with prioritized fields
4. **Scoring Profiles**: Custom relevance scoring for educational content
5. **Index Management**: Creation, recreation, and statistics capabilities
6. **Performance Optimization**: Field-specific analyzers and search configurations

## Index Schema Features

### Core Content Fields

- **Text Content**: Full-text search with Microsoft English analyzer
- **Vector Embeddings**: 1536-dimension vectors for semantic similarity
- **Metadata**: Comprehensive package and file information
- **Chunking Support**: Built-in support for content segmentation

### Media-Specific Fields

- **PDF Content**: Page numbers, total pages, extracted text
- **Image Content**: Dimensions, format, AI-generated descriptions
- **Audio Content**: Duration, transcripts, analysis
- **Video Content**: Video ID, duration, insights, transcripts

### Advanced Search Features

- **Faceted Search**: Category, type, and metadata filtering
- **Semantic Search**: AI-powered understanding of search intent
- **Vector Search**: Similarity search using embeddings
- **Hybrid Scoring**: Combined relevance from multiple search modes

## How to Use

### Prerequisites

1. Azure AI Search service provisioned
2. Completed SCORM processing pipeline outputs
3. Python 3.8+ environment with required dependencies

### Setup

1. **Install Dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure Environment Variables**:
   Ensure your `.env` file contains:
   ```bash
   # Azure AI Search
   AZURE_SEARCH_ENDPOINT=https://your-search-service.search.windows.net
   AZURE_SEARCH_KEY=your_admin_key
   SEARCH_INDEX_NAME=SCORMScopeAI-scorm-content
   ```

### Command Line Usage

**Create New Index**:

```bash
python search_index.py
```

**Force Recreate Index (Delete Existing)**:

```bash
python search_index.py --recreate
```

**View Index Statistics Only**:

```bash
python search_index.py --stats-only
```

**Get Help**:

```bash
python search_index.py --help
```

### Sample Output

```
============================================================
SCORM CONTENT SEARCH INDEX SETUP
============================================================
📝 Index 'SCORMScopeAI-scorm-content' doesn't exist, creating new index
Creating optimized hybrid search index: SCORMScopeAI-scorm-content
✅ Created optimized hybrid index: SCORMScopeAI-scorm-content
  - Fields: 36
  - Vector search: Enabled with text-embedding-ada-002
  - Semantic search: Enabled
  - Scoring profiles: 2
  - Collection fields: keywords, topics, tags, authors

Index Statistics for 'SCORMScopeAI-scorm-content':
  - Document Count: 0
  - Storage Size: 0 bytes

✅ Index creation complete!

Next steps:
1. Run 'python scorm_indexer.py' to index your SCORM content
2. Use 'python search_query.py' to test searches
```

## Index Schema Details

### Primary Fields

#### Identification and Metadata

```python
# Unique document identifier
SimpleField(name="id", type=String, key=True, sortable=True, filterable=True)

# Package information
SearchableField(name="packageId", type=String, searchable=True, filterable=True, facetable=True)
SearchableField(name="packageTitle", type=String, searchable=True, analyzer=EN_MICROSOFT)

# File information
SearchableField(name="filePath", type=String, searchable=True, filterable=True)
SimpleField(name="fileName", type=String, filterable=True, facetable=True)
SimpleField(name="contentType", type=String, filterable=True, facetable=True)
SimpleField(name="fileExtension", type=String, filterable=True, facetable=True)
```

#### Content Fields

```python
# Main searchable content
SearchableField(name="content", type=String, searchable=True, analyzer=EN_MICROSOFT)
SearchableField(name="title", type=String, searchable=True, analyzer=EN_MICROSOFT)
SearchableField(name="description", type=String, searchable=True, analyzer=EN_MICROSOFT)

# Vector embeddings for semantic search
SearchField(name="contentVector", type=Collection(Single),
           vector_search_dimensions=1536, vector_search_profile_name="vector-profile")
SearchField(name="titleVector", type=Collection(Single),
           vector_search_dimensions=1536, vector_search_profile_name="vector-profile")
```

#### Collection Fields

```python
# Multi-value fields for rich metadata
SearchField(name="keywords", type=Collection(String), searchable=True, filterable=True, facetable=True)
SearchField(name="topics", type=Collection(String), searchable=True, filterable=True, facetable=True)
SearchField(name="tags", type=Collection(String), searchable=True, filterable=True, facetable=True)
SearchField(name="authors", type=Collection(String), searchable=True, filterable=True, facetable=True)
```

#### Media-Specific Fields

```python
# General media fields
SimpleField(name="duration", type=Double, filterable=True, sortable=True)
SimpleField(name="language", type=String, filterable=True, facetable=True)

# PDF-specific fields
SimpleField(name="pageNumber", type=Int32, filterable=True, sortable=True)
SimpleField(name="totalPages", type=Int32, filterable=True)

# Image-specific fields
SimpleField(name="imageWidth", type=Int32, filterable=True)
SimpleField(name="imageHeight", type=Int32, filterable=True)
SimpleField(name="imageFormat", type=String, filterable=True, facetable=True)

# Video-specific fields
SimpleField(name="videoId", type=String, filterable=True)
```

#### Processing Metadata

```python
# Content chunking information
SimpleField(name="chunkId", type=String, filterable=True)
SimpleField(name="chunkIndex", type=Int32, filterable=True, sortable=True)
SimpleField(name="totalChunks", type=Int32, filterable=True)
SimpleField(name="parentId", type=String, filterable=True)

# Processing timestamps
SimpleField(name="processingTimestamp", type=DateTimeOffset, filterable=True, sortable=True)
SimpleField(name="lastUpdated", type=DateTimeOffset, filterable=True, sortable=True)

# Source tracking
SimpleField(name="sourceFile", type=String, filterable=True)
SimpleField(name="contentSubtype", type=String, filterable=True, facetable=True)

# Raw metadata storage
SimpleField(name="metadata", type=String)
```

## Vector Search Configuration

### HNSW Algorithm Setup

```python
vector_search = VectorSearch(
    algorithms=[
        HnswAlgorithmConfiguration(
            name="hnsw-algorithm",
            kind=VectorSearchAlgorithmKind.HNSW,
            parameters={
                "m": 4,                    # Number of bi-directional links
                "efConstruction": 400,     # Size of dynamic candidate list
                "efSearch": 500,           # Size of dynamic candidate list for search
                "metric": VectorSearchAlgorithmMetric.COSINE  # Cosine similarity
            }
        )
    ],
    profiles=[
        VectorSearchProfile(
            name="vector-profile",
            algorithm_configuration_name="hnsw-algorithm"
        )
    ]
)
```

### Vector Field Configuration

- **Dimensions**: 1536 (optimized for text-embedding-ada-002)
- **Algorithm**: HNSW (Hierarchical Navigable Small World)
- **Metric**: Cosine similarity for semantic relevance
- **Performance**: Optimized for both speed and accuracy

## Semantic Search Configuration

### Semantic Field Prioritization

```python
semantic_config = SemanticConfiguration(
    name="semantic-config",
    prioritized_fields=SemanticPrioritizedFields(
        title_field=SemanticField(field_name="title"),
        content_fields=[
            SemanticField(field_name="content"),
            SemanticField(field_name="description")
        ],
        keywords_fields=[
            SemanticField(field_name="keywords"),
            SemanticField(field_name="topics"),
            SemanticField(field_name="tags")
        ]
    )
)
```

### Semantic Search Benefits

- **Intent Understanding**: AI-powered understanding of search queries
- **Contextual Relevance**: Goes beyond keyword matching
- **Educational Focus**: Optimized for training and educational content
- **Automatic Summarization**: Generates relevant snippets from results

## Scoring Profiles

### Content-Focused Scoring

```python
ScoringProfile(
    name="content-boost",
    text_weights=TextWeights(
        weights={
            "title": 5.0,           # Highest priority for titles
            "content": 3.0,         # Main content relevance
            "keywords": 4.0,        # Important for topic matching
            "topics": 4.0,          # Subject area relevance
            "description": 2.0      # Supporting information
        }
    )
)
```

### Metadata-Focused Scoring

```python
ScoringProfile(
    name="metadata-boost",
    text_weights=TextWeights(
        weights={
            "packageTitle": 3.0,    # Package-level relevance
            "title": 4.0,           # Document titles
            "tags": 3.5,            # Categorical relevance
            "keywords": 3.5         # Topic matching
        }
    )
)
```

## Dependencies

### Core Python Libraries

- `os`: Environment variable access
- `sys`: System configuration
- `io`: Text encoding management
- `datetime`: Timestamp handling
- `typing`: Type hints for better code quality

### Azure SDK Libraries

- `azure-core`: Core Azure functionality and credentials
- `azure-search-documents`: Azure AI Search client and index management

### Third-Party Libraries

- `python-dotenv`: Environment variable management

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable                | Default                | Description                      |
| ----------------------- | ---------------------- | -------------------------------- |
| `AZURE_SEARCH_ENDPOINT` | Required               | Azure AI Search service endpoint |
| `AZURE_SEARCH_KEY`      | Required               | Azure AI Search admin key        |
| `SEARCH_INDEX_NAME`     | `SCORMScopeAI-scorm-content` | Name of the search index         |

## Advanced Features

### Field Analyzers

- **English Microsoft Analyzer**: Optimized for English educational content
- **Keyword Analyzer**: Exact matching for IDs and structured data
- **Language-Specific**: Configurable for multilingual content

### Search Capabilities

```python
# Example search scenarios supported:

# 1. Full-text search
"safety procedures workplace"

# 2. Filtered search
"safety" + filter by contentType="video"

# 3. Faceted search
Group results by packageId, contentType, topics

# 4. Vector similarity search
search_vector = [0.1, -0.2, 0.3, ...]  # 1536-dimensional embedding

# 5. Hybrid search (combines all above)
text + vector + filters + semantic ranking
```

### Performance Optimizations

- **Field-Specific Indexing**: Only necessary fields are searchable
- **Efficient Filtering**: Proper filterable/facetable field configuration
- **Vector Optimization**: HNSW algorithm tuned for educational content
- **Memory Management**: Balanced between search speed and index size

## Integration with SCORM Pipeline

This index is designed to work with all outputs from the SCORM processing pipeline:

**Input Sources**:

- [`scorm_extractor.py`](../1_extractor/scorm_extractor.py) - Package structure and file metadata
- [`text_files_extractor.py`](../2_text-processor/text_files_extractor.py) - Text content and descriptions
- [`azure_ai_doc_intel.py`](../3_pdf-processor/azure_ai_doc_intel.py) - PDF content and structure
- [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py) - Image descriptions and metadata
- [`azure_audio_extract.py`](../5_audio-processor/azure_audio_extract.py) - Audio transcripts and analysis
- [`azure_vid_indexer.py`](../6_video-processor/azure_vid_indexer.py) - Video insights and transcripts

**Next Steps**:

- [`scorm_indexer.py`](scorm_indexer.py) - Populates the index with processed content
- [`search_query.py`](search_query.py) - Query interface for testing and demonstration

## Index Management

### Creation and Recreation

```python
# Check if index exists
existing_index = index_client.get_index(index_name)

# Delete and recreate if needed
index_client.delete_index(index_name)
new_index = index_client.create_or_update_index(index_definition)
```

### Statistics and Monitoring

```python
# Get index statistics
stats = index_client.get_index_statistics(index_name)
print(f"Documents: {stats.document_count:,}")
print(f"Storage: {stats.storage_size:,} bytes")
```

### Schema Evolution

- **Backward Compatibility**: New fields can be added without recreation
- **Breaking Changes**: Field type changes require index recreation
- **Migration Strategy**: Export data before schema changes

## Best Practices

### Index Design

1. **Field Selection**: Only make fields searchable/filterable if needed
2. **Analyzer Choice**: Use appropriate analyzers for content types
3. **Vector Dimensions**: Match embedding model dimensions exactly
4. **Collection Fields**: Use for multi-value metadata like keywords

### Performance Optimization

1. **Scoring Profiles**: Create profiles for different search scenarios
2. **Field Weights**: Balance relevance across content types
3. **Filter Strategy**: Use filters to reduce search scope
4. **Facet Configuration**: Enable facets for navigation features

### Security Considerations

1. **Admin Keys**: Protect admin keys for index management
2. **Query Keys**: Use query keys for search applications
3. **Network Security**: Configure IP restrictions if needed
4. **Data Privacy**: Consider sensitive content in educational materials

## Troubleshooting

### Common Issues

1. **Index Already Exists**: Use `--recreate` flag to force recreation
2. **Authentication Errors**: Verify AZURE_SEARCH_KEY and endpoint
3. **Schema Errors**: Check field type compatibility
4. **Vector Dimensions**: Ensure embeddings match 1536 dimensions

### Performance Issues

1. **Large Indices**: Monitor storage size and document count
2. **Query Performance**: Use appropriate filters and scoring profiles
3. **Vector Search Speed**: Tune HNSW parameters for your data size
4. **Memory Usage**: Balance between search quality and resource usage

### Debugging

```bash
# Test connection and view current index
python search_index.py --stats-only

# Force recreate if schema changes needed
python search_index.py --recreate

# Check Azure portal for detailed index metrics
```

## Advanced Configuration

### Custom Field Types

```python
# Complex nested objects
ComplexField(
    name="nestedMetadata",
    fields=[
        SimpleField(name="category", type=String),
        SimpleField(name="priority", type=Int32)
    ]
)
```

### Multiple Vector Fields

```python
# Different embedding models or content types
SearchField(name="titleVector", vector_search_dimensions=1536)      # OpenAI
SearchField(name="contentVector", vector_search_dimensions=768)      # Sentence transformers
SearchField(name="imageVector", vector_search_dimensions=512)        # Image embeddings
```

### Custom Scoring Functions

```python
# Boost recent content
FreshnessScoringFunction(
    field_name="lastUpdated",
    boost=2.0,
    parameters={
        "boostingDuration": "P30D"  # 30 days
    }
)

# Boost based on content quality
TagScoringFunction(
    field_name="tags",
    boost=1.5,
    parameters={
        "tagsParameter": "high-quality"
    }
)
```

This comprehensive README provides all the essential information about the Azure AI Search Index Creator, including its sophisticated schema design, hybrid search capabilities, and integration with the complete SCORM processing pipeline.
