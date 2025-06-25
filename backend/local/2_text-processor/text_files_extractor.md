# Text Files Extractor

## Summary

The Text Files Extractor is a high-performance Python script designed to extract and process text content from SCORM packages stored in Azure Blob Storage. It processes HTML, XML, JSON, JavaScript, CSS, and other text-based files extracted by the SCORM Extractor, converting them into clean, searchable text suitable for AI indexing and search operations.

## Value Proposition

- **Intelligent Text Extraction**: Handles multiple file formats with optimized parsing strategies
- **High Performance**: Supports both asynchronous and parallel processing for optimal throughput
- **Scalable Architecture**: Process single packages or entire collections with configurable batch sizes
- **Smart Caching**: Avoids reprocessing already extracted content unless forced
- **Comprehensive Reporting**: Detailed job reports and master summaries for tracking and auditing
- **Memory Optimized**: Efficient text extraction with minimal memory footprint
- **Cloud-Native**: Built for Azure Blob Storage integration

## Azure Services Used

- **Azure Blob Storage**: Primary storage for input SCORM packages and processed text output
- **Azure Identity**: Secure authentication using DefaultAzureCredential
- **Azure Storage SDK**: Both synchronous and asynchronous blob operations for optimal performance

## Architecture

The text extractor follows a sophisticated processing pipeline:

1. **Package Discovery**: Identifies SCORM packages from manifest files
2. **File Filtering**: Selects text-based files from package manifests
3. **Smart Processing**: Chooses async or parallel processing based on package size
4. **Text Extraction**: Converts various file formats to clean text
5. **Consolidation**: Creates unified text indices per package
6. **Reporting**: Generates detailed processing reports and master summaries

## Supported File Types

### Text Files

- **HTML/XML**: Clean text extraction using BeautifulSoup with optimized parsing
- **JSON**: Recursive flattening of all string values
- **JavaScript/CSS**: Direct text content extraction
- **Plain Text**: UTF-8 and Latin-1 encoding support with fallback

### Processing Optimizations

- **HTML/XML**: Uses lxml parser when available for faster processing
- **JSON**: Optimized recursive flattening algorithm
- **Encoding Detection**: Smart UTF-8/Latin-1 detection with error handling
- **Memory Management**: Streaming processing for large files

## How to Use

### Prerequisites

1. Completed SCORM package extraction using [`scorm_extractor.py`](../1_extractor/scorm_extractor.py)
2. Azure Blob Storage with processed SCORM packages
3. Python 3.8+ environment with required dependencies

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

   # Processing Configuration
   MAX_WORKERS=8          # Parallel processing threads
   BATCH_SIZE=20          # Files per batch
   USE_ASYNC=true         # Enable async processing for large packages
   ```

### Command Line Usage

**Test Connection**:

```bash
python text_files_extractor.py --test-connection
```

**Process Single Package**:

```bash
python text_files_extractor.py --prefix scorm-output/PackageName
```

**Force Reprocess Single Package**:

```bash
python text_files_extractor.py --prefix scorm-output/PackageName --force
```

**Process All Packages**:

```bash
python text_files_extractor.py --all
```

**Process All Packages in Batches**:

```bash
python text_files_extractor.py --all --batch 5
```

**Force Reprocess All Packages**:

```bash
python text_files_extractor.py --all --force
```

**List Available Packages**:

```bash
python text_files_extractor.py
```

### Output Structure

The script creates text indices and reports in Azure Blob Storage:

```
scorm-output/
├── package1/
│   ├── package1_manifest.json                    # Original manifest
│   ├── package1_text.json                        # Consolidated text index
│   ├── package1_text_processing_report_latest.json
│   └── package1_text_processing_report_20250625_143022.json
├── package2/
│   └── ...
└── text_processing_master_report_20250625_143022.json
```

#### Text Index Format

```json
{
  "path/to/file.html": "Extracted clean text content...",
  "scripts/main.js": "JavaScript code content...",
  "data/config.json": "Flattened JSON values..."
}
```

#### Individual Job Report Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "timestamp": "2025-06-25T14:30:22Z",
  "total_text_files": 45,
  "processed": 45,
  "skipped": 0,
  "failed": 0,
  "force_reprocess": false,
  "processing_time_seconds": 12.5,
  "files_per_second": 3.6,
  "text_index_path": "scorm-output/PackageName/PackageName_text.json"
}
```

#### Master Report Format

```json
{
  "job_type": "text_processing_batch",
  "timestamp": "2025-06-25T14:30:22Z",
  "packages_processed": 10,
  "total_processed": 450,
  "total_skipped": 0,
  "total_failed": 0,
  "force_reprocess": false,
  "total_time_seconds": 125.3,
  "packages_per_hour": 287.4,
  "individual_reports": ["path/to/report1.json", "..."],
  "text_indices": [
    {
      "package": "scorm-output/Package1",
      "text_index": "scorm-output/Package1/Package1_text.json",
      "files_processed": 45
    }
  ]
}
```

## Dependencies

### Core Python Libraries

- `asyncio`: Asynchronous programming support
- `concurrent.futures`: Parallel processing capabilities
- `multiprocessing`: Multi-process support
- `json`: JSON data processing
- `argparse`: Command-line argument parsing
- `pathlib`: Modern path handling
- `logging`: Comprehensive logging system
- `datetime`: Timestamp management

### Azure SDK Libraries

- `azure-storage-blob`: Blob storage operations (sync and async)
- `azure-core`: Core Azure functionality and exceptions
- `azure-identity`: Authentication (inherited from environment)

### Third-Party Libraries

- `python-dotenv`: Environment variable management
- `beautifulsoup4`: HTML/XML parsing and text extraction
- `aiofiles`: Asynchronous file operations

### Optional Performance Libraries

- `lxml`: Faster XML/HTML parsing (automatically detected and used)

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable          | Default  | Description                                    |
| ----------------- | -------- | ---------------------------------------------- |
| `BLOB_CONN_STR`   | Required | Azure Blob Storage connection string           |
| `INPUT_CONTAINER` | Required | Container name for SCORM packages              |
| `MAX_WORKERS`     | `8`      | Maximum parallel processing threads            |
| `BATCH_SIZE`      | `20`     | Files per batch for processing                 |
| `USE_ASYNC`       | `true`   | Enable async processing for packages >50 files |

## Performance Features

### Processing Modes

- **Async Mode**: For packages with >50 text files, uses asynchronous I/O
- **Parallel Mode**: For smaller packages, uses ThreadPoolExecutor
- **Batch Processing**: Configurable batch sizes for memory management

### Optimizations

- **Smart Skipping**: Avoids reprocessing existing text indices
- **Parser Caching**: Reuses BeautifulSoup parsers for efficiency
- **Encoding Detection**: Efficient UTF-8/Latin-1 detection
- **Memory Management**: Streaming and batch processing for large datasets

### Performance Monitoring

- Files per second tracking
- Processing time measurements
- Packages per hour calculations
- Detailed progress logging

## Error Handling

Comprehensive error handling includes:

- **Network Timeouts**: Graceful handling of Azure API timeouts
- **File Corruption**: Safe processing of malformed files
- **Encoding Issues**: Fallback encoding strategies
- **Missing Dependencies**: Clear error messages for missing packages
- **Resource Limits**: Memory and processing limits management

## Integration Pipeline

This extractor is part of the SCORM processing pipeline:

**Previous Stage**: [`scorm_extractor.py`](../1_extractor/scorm_extractor.py) - Extracts and organizes SCORM packages

**Next Stages**:

- [`azure_ai_doc_intel.py`](../3_pdf-processor/azure_ai_doc_intel.py) - PDF processing
- [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py) - Image processing
- [`azure_audio_extract.py`](../5_audio-processor/azure_audio_extract.py) - Audio processing
- [`azure_vid_indexer.py`](../6_video-processor/azure_vid_indexer.py) - Video processing
- [`index_pipeline.py`](../7_azure-ai-index/index_pipeline.py) - AI indexing

## Monitoring and Logging

### Log Levels

- **INFO**: Processing progress, completion status
- **WARNING**: Non-critical issues, missing files
- **ERROR**: Processing failures, connection issues

### Key Metrics Tracked

- Processing time per package
- Files processed per second
- Success/failure rates
- Memory usage patterns
- Network I/O performance

## Advanced Usage

### Programmatic Integration

```python
from text_files_extractor import process_single_package_with_report

# Process a single package
result = process_single_package_with_report(
    prefix="scorm-output/MyPackage",
    force_reprocess=False
)

print(f"Processed: {result['processed']} files")
print(f"Report: {result['report_path']}")
```

### Custom Batch Processing

```python
from text_files_extractor import process_multiple_packages, get_all_packages

# Get all packages and process in custom batches
packages = get_all_packages()
batch_size = 3

for i in range(0, len(packages), batch_size):
    batch = packages[i:i + batch_size]
    process_multiple_packages(batch, force_reprocess=False)
```

## Troubleshooting

### Common Issues

1. **Connection Failures**: Use `--test-connection` to verify Azure access
2. **Memory Issues**: Reduce `MAX_WORKERS` and `BATCH_SIZE`
3. **Slow Processing**: Enable async mode and increase worker count
4. **Encoding Errors**: Check file formats and encoding settings

### Performance Tuning

- Increase `MAX_WORKERS` for CPU-bound workloads
- Enable async processing for I/O-bound workloads
- Adjust `BATCH_SIZE` based on available memory
- Use `--batch` parameter for large-scale processing
