# SCORM Content Indexing Orchestrator

## Overview

The `indexer_all.py` script is an orchestrator that manages and runs multiple specialized indexers to process and index SCORM training content into Azure AI Search. It coordinates the execution of individual indexers for different content types (text, PDF, images, audio, and video) and provides comprehensive reporting.

## Features

- 🚀 **Automated Orchestration**: Runs all indexers in sequence with proper error handling
- 📊 **Comprehensive Reporting**: Generates detailed reports for each indexer and overall summary
- ⏱️ **Performance Tracking**: Monitors execution time for each indexer
- 🔧 **Flexible Control**: Skip specific indexers as needed
- 📈 **Progress Monitoring**: Real-time progress updates with detailed logging
- ☁️ **Azure Integration**: Seamlessly works with Azure Blob Storage and Azure AI Search

## Prerequisites

1. **Python 3.8+** installed
2. **Azure Resources**:
   - Azure Storage Account with blob container
   - Azure AI Search service
   - Azure OpenAI service (for embeddings)
3. **Environment Variables** configured in `.env` file:
   ```
   BLOB_CONN_STR=<your-azure-storage-connection-string>
   INPUT_CONTAINER=<your-blob-container-name>
   AZURE_SEARCH_ENDPOINT=<your-search-endpoint>
   AZURE_SEARCH_KEY=<your-search-key>
   AZURE_SEARCH_INDEX_NAME=SCORMScopeAI-scorm-content
   AZURE_OPENAI_ENDPOINT=<your-openai-endpoint>
   AZURE_OPENAI_API_KEY=<your-openai-key>
   AZURE_OPENAI_EMBEDDING_DEPLOYMENT=<your-embedding-model>
   ```

## Installation

1. Install required Python packages:

   ```bash
   pip install azure-storage-blob azure-search-documents azure-ai-openai python-dotenv tqdm
   ```

2. Ensure all individual indexer scripts are present in the same directory:
   - `indexer_text.py` - Text content indexer
   - `indexer_pdfs.py` - PDF document indexer
   - `indexer_images.py` - Image description indexer
   - `indexer_audio.py` - Audio transcription indexer
   - `indexer_video.py` - Video transcript indexer

## Usage

### Basic Usage

Run all indexers:

```bash
python indexer_all.py
```

### Skip Specific Indexers

Skip audio and video indexers:

```bash
python indexer_all.py --skip audio video
```

### Custom Index Name

Use a different Azure AI Search index:

```bash
python indexer_all.py --index-name SCORMScopeAI-test-index
```

### Combined Options

```bash
python indexer_all.py --index-name SCORMScopeAI-prod --skip image
```

## Command Line Arguments

| Argument       | Type   | Description                                                           | Default              |
| -------------- | ------ | --------------------------------------------------------------------- | -------------------- |
| `--skip`       | List   | Skip specific indexer types (choices: text, pdf, image, audio, video) | None                 |
| `--index-name` | String | Name of the Azure AI Search index                                     | SCORMScopeAI-scorm-content |

## Output

### Console Output

The orchestrator provides detailed console output with:

- 📄 Real-time status updates for each indexer
- ⏱️ Execution time for each operation
- ✅ Success/failure indicators
- 📊 Final summary statistics

### Reports

Reports are saved to Azure Blob Storage in the `indexing_reports/` folder:

1. **Individual Indexer Reports**: Each indexer generates its own report

   - Format: `{type}_indexing_report_{timestamp}.json`
   - Example: `text_indexing_report_20240115_143052.json`

2. **Orchestration Report**: Overall summary report
   - Format: `orchestration_report_{timestamp}.json`
   - Contains:
     - Total execution time
     - Success/failure counts
     - Document statistics
     - Individual indexer results

## Indexers Overview

| Indexer  | Content Type         | Description                                                         |
| -------- | -------------------- | ------------------------------------------------------------------- |
| 📄 Text  | HTML, TXT files      | Indexes text content with language detection and keyword extraction |
| 📑 PDF   | PDF documents        | Processes PDF content with chunking and embeddings                  |
| 🖼️ Image | Image descriptions   | Indexes AI-generated image descriptions and metadata                |
| 🎵 Audio | Audio transcriptions | Processes speech-to-text transcriptions                             |
| 🎬 Video | Video transcripts    | Indexes video transcripts and insights                              |

## Error Handling

- Each indexer runs in its own subprocess for isolation
- Failures in one indexer don't affect others
- Detailed error messages are captured and reported
- All errors are logged with timestamps

## Monitoring Progress

The orchestrator shows:

```
============================================================
📄 Running Text Indexer
============================================================
Description: Text content from HTML, TXT files
Script: indexer_text.py
🚀 Executing: python indexer_text.py --index-name SCORMScopeAI-scorm-content
✅ Text indexer completed successfully!
⏱️ Duration: 45.2 seconds
```

## Final Summary Example

```
############################################################
📊 INDEXING ORCHESTRATION COMPLETE
############################################################
Total Duration: 5m 23s
Indexers Run: 5
✅ Successful: 5
❌ Failed: 0
⏭️ Skipped: 0

📈 Documents Summary:
  - Total Indexed: 15,432
  - Total Failed: 23

📋 Per-Indexer Results:
  ✅ Text: success
     - Documents: 8,234 indexed, 12 failed
  ✅ PDF: success
     - Documents: 3,456 indexed, 5 failed
  ✅ Image: success
     - Documents: 2,123 indexed, 3 failed
  ✅ Audio: success
     - Documents: 987 indexed, 2 failed
  ✅ Video: success
     - Documents: 632 indexed, 1 failed
```

## Troubleshooting

### Common Issues

1. **Missing Environment Variables**

   - Error: `Missing required environment variables for blob storage`
   - Solution: Ensure `.env` file exists with all required variables

2. **Script Not Found**

   - Error: `Script not found: indexer_xxx.py`
   - Solution: Ensure all indexer scripts are in the same directory

3. **Azure Connection Errors**
   - Check your connection strings and network connectivity
   - Verify Azure resource permissions

### Debug Mode

For verbose output from individual indexers:

```bash
python indexer_all.py --verbose  # If supported by individual indexers
```

## Best Practices

1. **Run Order**: The default order (text → PDF → image → audio → video) is optimized for dependencies
2. **Resource Usage**: Monitor memory usage, especially for large datasets
3. **Scheduling**: Consider running during off-peak hours for large indexing jobs
4. **Incremental Updates**: Individual indexers may support incremental updates to avoid re-processing

## Support

For issues or questions:

1. Check individual indexer logs in the console output
2. Review the generated reports in Azure Blob Storage
3. Examine the orchestration report for overall status

## License

This script is part of the
