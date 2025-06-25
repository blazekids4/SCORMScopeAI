# Azure AI Document Intelligence PDF Processor

## Summary

The Azure AI Document Intelligence PDF Processor is a sophisticated Python script that extracts text, tables, and structural information from PDF documents within SCORM packages using Azure's Document Intelligence service. It processes PDFs at scale with parallel and asynchronous processing capabilities, creating clean, searchable text suitable for AI indexing and knowledge management systems.

## Value Proposition

- **Advanced PDF Processing**: Leverages Azure Document Intelligence for high-quality text and layout extraction
- **Intelligent Content Filtering**: Distinguishes between readable content and code/CSS fragments
- **Scalable Architecture**: Supports both parallel and asynchronous processing with configurable batch sizes
- **Comprehensive Text Extraction**: Extracts paragraphs, tables, and structured content with context preservation
- **Unified Output**: Creates consolidated extracts combining all PDFs from a package
- **Robust Error Handling**: Includes retry logic and comprehensive error reporting
- **Performance Optimization**: Memory-efficient processing with progress tracking and ETA calculations

## Azure Services Used

- **Azure Document Intelligence**: Advanced document analysis and text extraction service
- **Azure Blob Storage**: Storage for input PDFs and processed output
- **Azure Identity**: Secure authentication using AzureKeyCredential
- **Azure Storage SDK**: Both synchronous and asynchronous blob operations

## Architecture

The PDF processor follows a sophisticated multi-stage pipeline:

1. **Package Discovery**: Identifies PDF files from SCORM package manifests
2. **Intelligent Processing**: Chooses optimal processing mode based on file count
3. **Document Analysis**: Uses Azure Document Intelligence for layout-aware text extraction
4. **Content Filtering**: Separates readable content from code/CSS fragments
5. **Structured Extraction**: Organizes content into paragraphs, tables, and clean text
6. **Unified Consolidation**: Creates package-level consolidated extracts
7. **Comprehensive Reporting**: Generates detailed processing reports and statistics

## Content Extraction Features

### Text Processing

- **Layout-Aware Extraction**: Preserves document structure and reading order
- **Content Filtering**: Automatically filters out CSS, JavaScript, and code fragments
- **Paragraph Detection**: Extracts structured paragraphs with role identification
- **Clean Text Generation**: Creates readable content suitable for AI processing

### Table Extraction

- **Structured Tables**: Extracts tables with row/column organization
- **Cell Content**: Preserves individual cell content and positioning
- **Table Metadata**: Includes row and column counts for structure analysis

### Advanced Features

- **Multi-Page Support**: Handles complex multi-page documents
- **Error Recovery**: Graceful handling of corrupted or problematic PDFs
- **Progress Tracking**: Real-time progress monitoring with ETA calculations
- **Memory Optimization**: Streaming processing for large documents

## How to Use

### Prerequisites

1. Completed SCORM package extraction using [`scorm_extractor.py`](../1_extractor/scorm_extractor.py)
2. Azure Document Intelligence service provisioned
3. Azure Blob Storage with SCORM packages
4. Python 3.8+ environment with required dependencies

### Setup

1. **Install Dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure Environment Variables**:
   Ensure your `.env` file contains:

   ```bash
   # Azure Blob Storage
   BLOB_CONN_STR=your_connection_string
   INPUT_CONTAINER=your_input_container

   # Azure Document Intelligence
   AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://your-resource.cognitiveservices.azure.com/
   AZURE_DOCUMENT_INTELLIGENCE_KEY=your_api_key

   # Processing Configuration
   MAX_WORKERS=4          # Parallel processing threads
   BATCH_SIZE=5           # PDFs per batch (async mode)
   USE_ASYNC=true         # Enable async for packages >10 PDFs
   MAX_RETRIES=3          # Retry attempts for failed PDFs
   RETRY_DELAY=2          # Delay between retries (seconds)
   ```

### Command Line Usage

**Process Single Package**:

```bash
python azure_ai_doc_intel.py --prefix scorm-output/PackageName
```

**Process All Packages**:

```bash
python azure_ai_doc_intel.py --all
```

**Help and Options**:

```bash
python azure_ai_doc_intel.py --help
```

### Output Structure

The script creates multiple output files in Azure Blob Storage:

```
scorm-output/
├── package1/
│   ├── package1_manifest.json                    # Original manifest
│   ├── document1_layout.json                     # Individual PDF analysis
│   ├── document2_layout.json
│   ├── package1_all_pdf_extracts.json           # Unified full extracts
│   ├── package1_all_pdf_text.json               # Unified text-only extracts
│   ├── package1_pdf_processing_report_latest.json
│   └── package1_pdf_processing_report_20250625_143022.json
├── package2/
│   └── ...
└── pdf_processing_master_report_20250625_143022.json
```

#### Individual PDF Analysis Format

```json
{
  "api_version": "2023-07-31",
  "model_id": "prebuilt-read",
  "content": "Full extracted text content...",
  "readable_content": "Filtered readable text without code...",
  "pages": [...],
  "tables": [
    {
      "row_count": 3,
      "column_count": 4,
      "cells": [
        {
          "content": "Cell content",
          "row_index": 0,
          "column_index": 0
        }
      ]
    }
  ],
  "paragraphs": [
    {
      "content": "Paragraph text content",
      "role": "title",
      "page_number": 1
    }
  ]
}
```

#### Unified Text Extract Format

```json
{
  "package_id": "PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "total_pdfs": 5,
  "documents": [
    {
      "source": "documents/manual.pdf",
      "content": "Clean readable text...",
      "paragraphs": ["Paragraph 1", "Paragraph 2"],
      "tables": [...]
    }
  ],
  "combined_text": "=== DOCUMENT: documents/manual.pdf ===\nContent..."
}
```

#### Job Report Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "start_time": "2025-06-25T14:30:00Z",
  "end_time": "2025-06-25T14:35:22Z",
  "processed_files": [
    {
      "path": "documents/manual.pdf",
      "output_path": "scorm-output/PackageName/manual_layout.json",
      "process_time": 12.5,
      "size": 2048576
    }
  ],
  "failed_files": [],
  "statistics": {
    "total_files": 5,
    "processed": 5,
    "failed": 0,
    "success_rate": 100.0,
    "total_time_seconds": 322.5,
    "average_time_per_file": 64.5,
    "processing_rate": 0.0155
  }
}
```

## Dependencies

### Core Python Libraries

- `asyncio`: Asynchronous programming support
- `concurrent.futures`: Parallel processing capabilities
- `json`: JSON data processing
- `argparse`: Command-line argument parsing
- `pathlib`: Modern path handling
- `logging`: Comprehensive logging system
- `datetime`: Timestamp management
- `time`: Performance timing
- `functools`: Function utilities

### Azure SDK Libraries

- `azure-ai-documentintelligence`: Document Intelligence service client (sync and async)
- `azure-core`: Core Azure functionality and credentials
- `azure-storage-blob`: Blob storage operations (sync and async)

### Third-Party Libraries

- `python-dotenv`: Environment variable management

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable                               | Default  | Description                                   |
| -------------------------------------- | -------- | --------------------------------------------- |
| `BLOB_CONN_STR`                        | Required | Azure Blob Storage connection string          |
| `INPUT_CONTAINER`                      | Required | Container name for SCORM packages             |
| `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` | Required | Document Intelligence service endpoint        |
| `AZURE_DOCUMENT_INTELLIGENCE_KEY`      | Required | Document Intelligence API key                 |
| `MAX_WORKERS`                          | `4`      | Maximum parallel processing threads           |
| `BATCH_SIZE`                           | `5`      | PDFs per batch in async mode                  |
| `USE_ASYNC`                            | `true`   | Enable async processing for packages >10 PDFs |
| `MAX_RETRIES`                          | `3`      | Retry attempts for failed PDF processing      |
| `RETRY_DELAY`                          | `2`      | Base delay between retries (seconds)          |

## Performance Features

### Processing Modes

- **Async Mode**: For packages with >10 PDFs, uses asynchronous Document Intelligence calls
- **Parallel Mode**: For smaller packages, uses ThreadPoolExecutor with shared clients
- **Batch Processing**: Configurable batch sizes for memory and API rate limit management

### Optimizations

- **Smart Content Filtering**: Removes CSS/JavaScript content from extracted text
- **Retry Logic**: Exponential backoff for transient failures
- **Progress Tracking**: Real-time progress with ETA calculations
- **Memory Management**: Streaming and efficient serialization
- **API Efficiency**: Thread-safe client management and connection pooling

### Performance Monitoring

- Processing time per PDF
- Files per second tracking
- Success/failure rates
- Memory usage optimization
- API call efficiency metrics

## Error Handling

Comprehensive error handling includes:

- **API Rate Limits**: Automatic retry with exponential backoff
- **Network Timeouts**: Graceful handling of Azure service timeouts
- **Corrupted PDFs**: Safe processing of malformed documents
- **Memory Limits**: Efficient processing of large documents
- **Authentication Issues**: Clear error messages for credential problems

## Content Quality Features

### Text Cleaning

- **Code Detection**: Identifies and filters CSS, JavaScript, and style content
- **Readable Content**: Extracts only human-readable text
- **Structure Preservation**: Maintains document hierarchy and organization
- **Table Formatting**: Preserves table structure and relationships

### Advanced Filtering

```python
def _is_code_content(self, text: str) -> bool:
    """Identifies code/CSS/JavaScript content"""
    code_indicators = [
        "{", "}", ";", "/*", "*/", "//",  # Syntax
        ".css", ".js", "function", "var",  # Keywords
        "background:", "position:", "display:",  # CSS properties
        "@media", "@import", "!important"  # CSS directives
    ]
    # Multiple indicator detection for accuracy
```

## Integration Pipeline

This processor is part of the SCORM processing pipeline:

**Previous Stage**: [`text_files_extractor.py`](../2_text-processor/text_files_extractor.py) - Text content extraction

**Next Stages**:

- [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py) - Image processing
- [`azure_audio_extract.py`](../5_audio-processor/azure_audio_extract.py) - Audio processing
- [`azure_vid_indexer.py`](../6_video-processor/azure_vid_indexer.py) - Video processing
- [`index_pipeline.py`](../7_azure-ai-index/index_pipeline.py) - AI indexing

## Advanced Usage

### Programmatic Integration

```python
from azure_ai_doc_intel import PDFProcessor

# Process a single package
processor = PDFProcessor("scorm-output/MyPackage")
pdf_files = get_pdf_files("scorm-output/MyPackage")

# Choose processing mode
if len(pdf_files) > 10:
    processed, failed = await processor.process_async_batches(pdf_files)
else:
    processed, failed = processor.process_parallel(pdf_files)

# Save results
unified_path, text_path = processor.save_unified_extract()
report_path = processor.save_job_report()
```

### Custom Processing Parameters

```python
# Adjust for high-volume processing
MAX_WORKERS = 8        # More parallel threads
BATCH_SIZE = 3         # Smaller batches for memory
MAX_RETRIES = 5        # More retries for reliability
```

## Monitoring and Logging

### Log Levels

- **INFO**: Processing progress, completion status, performance metrics
- **WARNING**: Retry attempts, non-critical issues
- **ERROR**: Processing failures, API errors
- **DEBUG**: Detailed processing information

### Key Metrics Tracked

- Processing time per PDF and overall
- Success/failure rates and error patterns
- API call efficiency and rate limiting
- Memory usage and optimization
- Progress tracking with ETA calculations

## Troubleshooting

### Common Issues

1. **API Rate Limits**: Reduce `MAX_WORKERS` and `BATCH_SIZE`
2. **Memory Issues**: Lower batch sizes and worker counts
3. **Authentication Failures**: Verify Document Intelligence credentials
4. **Network Timeouts**: Increase `MAX_RETRIES` and `RETRY_DELAY`
5. **PDF Corruption**: Check individual PDF processing logs

### Performance Tuning

- **High Volume**: Increase `MAX_WORKERS` for CPU-bound processing
- **Large Documents**: Use async mode with smaller `BATCH_SIZE`
- **Rate Limits**: Adjust retry parameters and worker counts
- **Memory Constraints**: Reduce parallel processing and batch sizes

### Service Limits

- **Document Intelligence**: 15 requests/second default limit
- **File Size**: 500MB maximum per document
- **Processing Time**: 120 seconds timeout per document
- **Concurrent Requests**: Based on service tier and configuration
