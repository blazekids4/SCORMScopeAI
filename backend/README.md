# SCORM Processing Pipeline - Backend

## Summary

This backend system provides a comprehensive pipeline for processing SCORM (Sharable Content Object Reference Model) training packages stored in Azure Blob Storage. It extracts, analyzes, and indexes content from SCORM packages, making them searchable through an AI-powered search interface. The system processes various content types including text, PDFs, images, audio, and video files, enhancing them with AI-generated metadata and making them available through Azure AI Search.

## Value Proposition

- **Automated Content Processing**: Eliminates manual extraction and processing of SCORM training materials
- **AI-Enhanced Search**: Provides intelligent search capabilities across hundreds of training modules
- **Multi-Format Support**: Handles text, PDF, images, audio, and video content within SCORM packages
- **Enterprise-Ready**: Scalable architecture designed for processing large volumes of training content
- **HR-Friendly Interface**: Enables HR employees to easily search and find relevant training materials using natural language queries

## Architecture Overview

```
SCORM Packages (Azure Blob) → Extraction → Processing → AI Enhancement → Indexing → Search API
```

The pipeline consists of several specialized processors:

1. **SCORM Extractor** - Unzips and organizes SCORM packages
2. **Text Processor** - Extracts and processes HTML/XML content
3. **PDF Processor** - Uses Azure Document Intelligence for PDF analysis
4. **Image Processor** - Analyzes images using computer vision
5. **Audio Processor** - Transcribes audio using Azure Speech Services
6. **Video Processor** - Indexes videos using Azure Video Indexer
7. **Search Indexer** - Creates searchable index in Azure AI Search
8. **Search Agent** - Provides LLM-enhanced search interface

## Azure Services Used

- **Azure Blob Storage** - Primary storage for SCORM packages and processed content
- **Azure AI Document Intelligence** - PDF text extraction and analysis
- **Azure Computer Vision** - Image analysis and text extraction
- **Azure Speech Services** - Audio transcription
- **Azure Video Indexer** - Video content analysis
- **Azure AI Search** - Vector and semantic search capabilities
- **Azure OpenAI** - LLM for query enhancement and response synthesis

## Prerequisites

### Environment Setup

1. Create a `.env` file in the backend directory with the following variables:

```env
# Azure Storage
BLOB_CONN_STR=your_blob_connection_string
INPUT_CONTAINER=SCORMScopeAI 
OUTPUT_PREFIX=scorm-output

# Azure AI Services
AZURE_AI_SERVICE_ENDPOINT=https://your-ai-service.cognitiveservices.azure.com/
AZURE_AI_SERVICE_KEY=your_ai_service_key

# Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://your-openai.openai.azure.com/
AZURE_OPENAI_API_KEY=your_openai_key
AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4o
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-ada-002

# Azure Search
AZURE_SEARCH_ENDPOINT=https://your-search.search.windows.net
AZURE_SEARCH_KEY=your_search_key
SEARCH_INDEX_NAME=SCORMScopeAI -scorm-content

# Azure Video Indexer (if using)
VIDEO_INDEXER_ACCOUNT_ID=your_account_id
VIDEO_INDEXER_API_KEY=your_api_key
VIDEO_INDEXER_LOCATION=your_location
```

### Python Environment

```bash
# Create virtual environment
python -m venv venv

# Activate environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## How to Use

### 1. Extract SCORM Packages

First, extract SCORM ZIP files from Azure Blob Storage:

```bash
cd 1_extractor
python scorm_extractor.py
```

This creates organized file structures in the `scorm-output/` directory.

### 2. Process Content by Type

Run each processor based on the content types in your SCORM packages:

```bash
# Process text/HTML files
cd 2_text-processor
python text_files_extractor.py --prefix <package_id>

# Process PDF documents
cd 3_pdf-processor
python azure_ai_doc_intel.py --prefix <package_id>

# Process images
cd 4_image-processor
python azure_image_extract.py --prefix <package_id>

# Process audio files
cd 5_audio-processor
python azure_audio_extract.py --prefix <package_id>

# Process videos (if applicable)
cd 6_video-processor
python azure_vid_indexer.py --prefix <package_id>
```

### 3. Index Content for Search

After processing, index the content for Azure AI Search:

```bash
cd 7_azure-ai-index
python scorm_indexer.py
```

### 4. Update Master Manifest

Generate a master manifest of all processed content:

```bash
python update_master_manifest.py
```

### 5. Run the Search API

Start the FastAPI server to enable search functionality:

```bash
# From backend directory
uvicorn app:app --host 0.0.0.0 --port 8000
```

## API Usage

### Search Endpoint

```bash
POST http://localhost:8000/scorm
Content-Type: application/json

{
  "prompt": "What are the safety procedures for chemical spills?"
}
```

### Response Format

```json
{
  "response": "**Chemical Spill Safety Procedures:**\n\n1. **Immediate Actions:**\n   - Alert nearby personnel\n   - Evacuate the immediate area if necessary\n   - Prevent spill from spreading using spill kits\n\n**Sources Used:**\n- Safety Manual - chemical_spill_procedures.pdf\n- Training Video - emergency_response.mp4"
}
```

## Search Features

The SCORM Search Agent provides:

- **Hybrid Search**: Combines keyword and semantic vector search
- **Query Enhancement**: Uses LLM to expand queries with synonyms and related terms
- **Content Type Filtering**: Search within specific file types (PDF, video, etc.)
- **Source Citations**: All responses include proper source attribution
- **Safety Highlighting**: Automatically emphasizes safety and compliance information

### Advanced Search Options

```python
# Search with query enhancement
answer = await scorm_search_agent.run_chat(prompt, enhance_query=True)

# Search specific content types
answer = await scorm_search_agent.run_chat_by_type(prompt, content_type="pdf")

# Adjust result count
answer = await scorm_search_agent.run_chat(prompt, top_k=10)
```

## File Structure

```
backend/
├── app.py                    # FastAPI application
├── requirements.txt          # Python dependencies
├── .env                      # Environment variables (create this)
├── 1_extractor/             # SCORM package extraction
├── 2_text-processor/        # HTML/XML text processing
├── 3_pdf-processor/         # PDF document processing
├── 4_image-processor/       # Image analysis
├── 5_audio-processor/       # Audio transcription
├── 6_video-processor/       # Video indexing
├── 7_azure-ai-index/        # Search indexing
├── scorm_chat/              # Search agent implementation
├── azure/                   # Azure deployment configurations
└── documentation/           # Additional documentation
```

## Monitoring and Logging

All components include comprehensive logging:

- Processing progress and statistics
- Error details with stack traces
- Performance metrics
- API request/response logs

View logs in real-time during processing or check log files for debugging.

## Troubleshooting

### Common Issues

1. **Authentication Errors**: Verify all Azure credentials in `.env` file
2. **Missing Dependencies**: Run `pip install -r requirements.txt`
3. **Processing Failures**: Check Azure service quotas and limits
4. **Search No Results**: Ensure indexing completed successfully
5. **API Connection Issues**: Verify firewall rules and network connectivity

### Debug Mode

Enable detailed logging:

```bash
export SEMANTIC_KERNEL_LOG_LEVEL=DEBUG
```

## Performance Optimization

- **Parallel Processing**: Use `--max-workers` parameter to control concurrency
- **Batch Operations**: Process multiple packages with `--all` flag
- **Caching**: Enable checkpoint files to resume interrupted processing
- **Resource Limits**: Monitor Azure API rate limits and adjust accordingly

## Contributing

When extending the pipeline:

1. Follow the existing processor pattern
2. Add comprehensive error handling
3. Include progress tracking and logging
4. Update documentation
5. Test with various SCORM package formats

## Support

For issues or questions:

1. Check the [troubleshooting guide](documentation/troubleshooting.md)
2. Review processor-specific documentation in each subdirectory
3. Check Azure service status and quotas
4. Review logs for detailed error information

## License

This project is proprietary to SCORMScopeAI . All rights reserved.
