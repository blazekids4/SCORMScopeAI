# SCORM Extractor

## Summary

The SCORM Extractor is a high-performance Python script designed to process SCORM (Sharable Content Object Reference Model) packages stored in Azure Blob Storage. It downloads, extracts, analyzes, and reorganizes SCORM ZIP packages into a structured format for further processing by downstream applications.

## Value Proposition

- **Automated Processing**: Eliminates manual extraction and organization of SCORM packages
- **Scalable Architecture**: Processes multiple packages in parallel with configurable concurrency
- **Cloud-Native**: Leverages Azure Blob Storage for seamless integration with Azure services
- **Memory Optimized**: Uses streaming downloads and batch uploads to handle large files efficiently
- **Comprehensive File Analysis**: Categorizes extracted files by type (text, PDF, images, audio, video)
- **Robust Error Handling**: Includes logging and error recovery mechanisms

## Azure Services Used

- **Azure Blob Storage**: Primary storage service for input SCORM packages and processed output
- **Azure Identity**: Authentication using DefaultAzureCredential for secure access
- **Azure Storage SDK**: Both synchronous and asynchronous blob operations

## Architecture

The script follows a multi-stage pipeline:

1. **Discovery**: Lists all ZIP files in the input container
2. **Download**: Streams SCORM packages from Azure Blob Storage
3. **Extraction**: Unzips packages to temporary directories
4. **Analysis**: Identifies and categorizes files by type and extension
5. **Upload**: Asynchronously uploads organized content back to Azure Blob Storage
6. **Cleanup**: Removes temporary files and directories

## File Categories

The extractor automatically categorizes files into:

- **Text**: HTML, JS, CSS, XML, JSON, TXT
- **PDF**: PDF documents
- **Images**: PNG, JPG, GIF
- **Audio**: MP3, WAV
- **Video**: MP4, MOV
- **Other**: Unrecognized file types

## How to Use

### Prerequisites

1. Azure Blob Storage account with appropriate containers
2. Azure credentials configured (Service Principal, Managed Identity, or Azure CLI)
3. Python 3.8+ environment

### Setup

1. **Install Dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure Environment Variables**:
   Create a `.env` file based on `.env.example`:

   ```bash
   # Azure Blob Storage
   BLOB_CONN_STR=your_connection_string
   INPUT_CONTAINER=your_input_container
   OUTPUT_PREFIX=scorm-output

   # Performance Tuning
   MAX_WORKERS=8
   BATCH_SIZE=20
   ```

3. **Upload SCORM Packages**:
   Place your SCORM ZIP files in the `scorm-input/` directory within your Azure Blob Storage container.

### Execution

**Standard Parallel Processing** (Recommended):

```bash
python scorm_extractor.py
```

**Alternative Batch Processing** (For memory-constrained environments):

```python
# Modify the main block in the script:
if __name__ == "__main__":
    prepare_packages_batch()  # Instead of prepare_packages_parallel()
```

### Output Structure

The script creates the following structure in Azure Blob Storage:

```
scorm-output/
├── package1/
│   ├── package1_manifest.json
│   ├── extracted_files/
│   │   ├── index.html
│   │   ├── content/
│   │   └── assets/
├── package2/
│   ├── package2_manifest.json
│   └── extracted_files/
```

Each manifest contains:

```json
{
  "packageId": "package_name",
  "files": [
    {
      "path": "relative/path/to/file.html",
      "extension": "html",
      "category": "text",
      "size": 2048
    }
  ]
}
```

## Dependencies

### Core Python Libraries

- `asyncio`: Asynchronous programming support
- `concurrent.futures`: Parallel processing capabilities
- `zipfile`: ZIP archive handling
- `tempfile`: Temporary file management
- `json`: JSON data processing
- `typing`: Type hints support

### Azure SDK Libraries

- `azure-identity`: Azure authentication
- `azure-storage-blob`: Blob storage operations
- `azure-core`: Core Azure functionality

### Third-Party Libraries

- `python-dotenv`: Environment variable management
- `aiofiles`: Asynchronous file operations

### Development Dependencies

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable          | Default        | Description                             |
| ----------------- | -------------- | --------------------------------------- |
| `BLOB_CONN_STR`   | Required       | Azure Blob Storage connection string    |
| `INPUT_CONTAINER` | Required       | Container name for input SCORM packages |
| `OUTPUT_PREFIX`   | `scorm-output` | Prefix for organized output structure   |
| `MAX_WORKERS`     | `8`            | Maximum parallel processing threads     |
| `BATCH_SIZE`      | `20`           | Files per batch for async uploads       |

## Performance Considerations

- **Memory Usage**: Streaming downloads and batch uploads minimize memory footprint
- **Concurrency**: Adjust `MAX_WORKERS` based on your system resources
- **Network**: Batch uploads reduce API calls and improve throughput
- **Storage**: Temporary files are cleaned up automatically

## Error Handling

The script includes comprehensive error handling:

- Permission errors during file extraction
- Network timeouts during Azure operations
- Corrupt or invalid ZIP files
- Insufficient disk space

All errors are logged with appropriate detail levels.

## Monitoring and Logging

The script provides detailed logging at INFO level:

- Package discovery and counts
- Processing progress and results
- Upload completion status
- Error details and stack traces

## Integration

This extractor is part of a larger SCORM processing pipeline that includes:

1. **Text Processing**: [`text_files_extractor.py`](../2_text-processor/text_files_extractor.py)
2. **PDF Processing**: [`azure_ai_doc_intel.py`](../3_pdf-processor/azure_ai_doc_intel.py)
3. **Image Processing**: [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py)
4. **Audio Processing**: [`azure_audio_extract.py`](../5_audio-processor/azure_audio_extract.py)
5. **Video Processing**: [`azure_vid_indexer.py`](../6_video-processor/azure_vid_indexer.py)
6. **Azure AI Indexing**: [`index_pipeline.py`](../7_azure-ai-index/index_pipeline.py)
