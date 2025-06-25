# Azure Video Indexer Processor

## Summary

The Azure Video Indexer Processor is a sophisticated Python script that analyzes and extracts insights from video content within SCORM packages using Azure Video Indexer. It processes videos at scale with parallel and asynchronous processing capabilities, generating comprehensive insights including transcripts, keywords, topics, faces, labels, OCR text, and scene analysis for AI indexing and knowledge management systems.

## Value Proposition

- **Advanced Video Analysis**: Leverages Azure Video Indexer for comprehensive multimedia content analysis
- **Multi-Modal Insights**: Extracts audio transcripts, visual elements, OCR text, and content understanding
- **Educational Content Focus**: Optimized for training videos, instructional content, and safety demonstrations
- **Scalable Processing**: Supports both parallel and asynchronous processing with configurable batch sizes
- **Smart Resumption**: Automatically skips previously processed videos for efficient incremental processing
- **Long-Running Operations**: Handles extended video processing with polling and timeout management
- **Unified Output**: Creates consolidated video insights and transcripts for entire packages
- **Comprehensive Reporting**: Detailed processing reports with performance metrics and error tracking

## Azure Services Used

- **Azure Video Indexer**: Advanced video analysis service for multimedia content understanding
- **Azure Blob Storage**: Storage for input videos and processed insights with SAS token generation
- **Azure Storage SDK**: Both synchronous and asynchronous blob operations

## Architecture

The video processor follows a sophisticated multi-stage pipeline:

1. **Package Discovery**: Identifies video files from SCORM package manifests
2. **Smart Filtering**: Skips previously processed videos for efficient incremental updates
3. **SAS URL Generation**: Creates secure temporary URLs for Azure Video Indexer access
4. **Video Upload**: Uploads videos to Azure Video Indexer for processing
5. **Processing Monitoring**: Polls Video Indexer service for completion status
6. **Insight Extraction**: Retrieves and processes comprehensive video insights
7. **Data Consolidation**: Creates unified insights, summaries, and transcript files
8. **Performance Tracking**: Monitors processing rates and provides detailed reporting

## Video Analysis Features

### Content Understanding

- **Speech Transcription**: High-quality speech-to-text with speaker identification
- **Visual Content Analysis**: Scene detection, object recognition, and content classification
- **OCR Text Extraction**: Identifies and extracts text visible in video frames
- **Face Detection**: Recognizes and tracks faces throughout video content
- **Brand Recognition**: Identifies logos and brand mentions in video content

### Educational Insights

- **Topic Extraction**: Identifies main themes and subjects covered in videos
- **Keyword Detection**: Extracts relevant keywords and key phrases
- **Scene Segmentation**: Breaks videos into logical scenes and segments
- **Content Labels**: Categorizes content with descriptive labels and tags

### Processing Optimizations

- **Long-Running Operations**: Handles video processing that can take minutes to hours
- **Polling Mechanism**: Efficient status checking with configurable intervals
- **Timeout Management**: Prevents indefinite waiting with configurable timeouts
- **Retry Logic**: Exponential backoff for transient failures

## How to Use

### Prerequisites

1. Completed SCORM package extraction using [`scorm_extractor.py`](../1_extractor/scorm_extractor.py)
2. Azure Video Indexer account and API access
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

   # Azure Video Indexer
   VIDEO_INDEXER_ACCESS_TOKEN=your_access_token
   VIDEO_INDEXER_STORAGE_ACCOUNT_NAME=your_storage_account
   VIDEO_INDEXER_LOCATION=your_region
   VIDEO_INDEXER_ACCOUNT_ID=your_account_id
   VIDEO_INDEXER_SUBSCRIPTION_KEY=your_subscription_key
   VIDEO_INDEXER_RESOURCE_GROUP=your_resource_group
   AZURE_SUBSCRIPTION_ID=your_subscription_id

   # Processing Configuration
   MAX_WORKERS=3          # Lower for video due to API limits
   BATCH_SIZE=3           # Videos per batch (async mode)
   USE_ASYNC=true         # Enable async for packages >2 videos
   MAX_RETRIES=3          # Retry attempts for failed video processing
   RETRY_DELAY=5          # Delay between retries (seconds)
   POLL_INTERVAL=30       # Seconds between status checks
   INDEXING_TIMEOUT=3600  # 1 hour timeout for video indexing
   ```

### Command Line Usage

**Test Connection**:

```bash
python azure_vid_indexer.py --test-connection
```

**Process Single Package**:

```bash
python azure_vid_indexer.py --prefix scorm-output/PackageName
```

**Process All Packages**:

```bash
python azure_vid_indexer.py --all
```

**Test Mode (Process First N Videos)**:

```bash
python azure_vid_indexer.py --prefix scorm-output/PackageName --test 2
```

**Force Reprocess All Videos**:

```bash
python azure_vid_indexer.py --prefix scorm-output/PackageName --force
```

**Process All Packages in Batches**:

```bash
python azure_vid_indexer.py --all --batch 2
```

**List Available Packages**:

```bash
python azure_vid_indexer.py
```

### Output Structure

The script creates comprehensive video analysis files in Azure Blob Storage:

```
scorm-output/
├── package1/
│   ├── package1_manifest.json                    # Original manifest
│   ├── package1_all_video_insights.json          # Unified full insights
│   ├── package1_video_insights_summary.json      # Summary insights only
│   ├── package1_video_transcripts.json           # Transcript-only file
│   ├── package1_video_processing_report_latest.json
│   └── package1_video_processing_report_20250625_143022.json
├── package2/
│   └── ...
└── video_processing_master_report_20250625_143022.json
```

#### Unified Video Insights Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "total_videos": 5,
  "new_this_run": 2,
  "previously_processed": 3,
  "videos": {
    "videos/safety-training.mp4": {
      "path": "videos/safety-training.mp4",
      "video_id": "abcd1234-5678-90ef-ghij-klmnopqrstuv",
      "file_size": 125829120,
      "processed_at": "2025-06-25T14:30:22Z",
      "insights": {
        "duration": 1245,
        "language": "en-US",
        "transcript": "Welcome to our comprehensive safety training program. Today we will cover proper procedures for handling hazardous materials in the workplace. First, let's review the safety data sheets...",
        "keywords": [
          {
            "name": "safety training",
            "confidence": 0.95,
            "instances": [{ "start": "00:00:05", "end": "00:00:08" }]
          },
          {
            "name": "hazardous materials",
            "confidence": 0.92,
            "instances": [{ "start": "00:00:25", "end": "00:00:28" }]
          }
        ],
        "topics": [
          {
            "name": "Workplace Safety",
            "confidence": 0.89,
            "instances": [{ "start": "00:00:00", "end": "00:05:30" }]
          }
        ],
        "faces": [
          {
            "id": 1,
            "name": "Speaker",
            "confidence": 0.87,
            "description": "Main presenter",
            "instances": [{ "start": "00:00:00", "end": "00:20:45" }]
          }
        ],
        "labels": [
          {
            "name": "safety equipment",
            "confidence": 0.94,
            "instances": [{ "start": "00:02:15", "end": "00:02:45" }]
          },
          {
            "name": "industrial facility",
            "confidence": 0.88,
            "instances": [{ "start": "00:00:00", "end": "00:20:45" }]
          }
        ],
        "scenes": [
          {
            "id": 1,
            "timeRange": { "start": "00:00:00", "end": "00:05:30" },
            "description": "Introduction and overview"
          },
          {
            "id": 2,
            "timeRange": { "start": "00:05:30", "end": "00:12:15" },
            "description": "Equipment demonstration"
          }
        ],
        "ocr": [
          {
            "text": "DANGER - HARD HAT AREA",
            "confidence": 0.96,
            "instances": [{ "start": "00:03:20", "end": "00:03:25" }]
          },
          {
            "text": "MSDS - Material Safety Data Sheet",
            "confidence": 0.91,
            "instances": [{ "start": "00:08:10", "end": "00:08:15" }]
          }
        ],
        "brands": [
          {
            "name": "OSHA",
            "confidence": 0.85,
            "instances": [{ "start": "00:01:30", "end": "00:01:35" }]
          }
        ]
      }
    }
  }
}
```

#### Summary Insights Format

```json
{
  "package_id": "PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "total_videos": 5,
  "new_this_run": 2,
  "videos": {
    "videos/safety-training.mp4": {
      "video_id": "abcd1234-5678-90ef-ghij-klmnopqrstuv",
      "duration": 1245,
      "language": "en-US",
      "transcript": "Welcome to our comprehensive safety training program...",
      "keywords": [
        "safety training",
        "hazardous materials",
        "PPE",
        "OSHA",
        "workplace safety"
      ],
      "topics": [
        "Workplace Safety",
        "Equipment Training",
        "Regulatory Compliance"
      ],
      "labels": [
        "safety equipment",
        "industrial facility",
        "training room",
        "demonstration"
      ]
    }
  }
}
```

#### Transcripts-Only Format

```json
{
  "package_id": "PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "transcripts": {
    "videos/safety-training.mp4": "Welcome to our comprehensive safety training program. Today we will cover proper procedures for handling hazardous materials in the workplace...",
    "videos/equipment-demo.mp4": "This demonstration will show you the correct way to operate the emergency shower and eyewash stations..."
  }
}
```

#### Job Report Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "start_time": "2025-06-25T14:30:00Z",
  "end_time": "2025-06-25T16:45:22Z",
  "previously_processed": 3,
  "skipped": 3,
  "processed_videos": [
    {
      "path": "videos/safety-training.mp4",
      "video_id": "abcd1234-5678-90ef-ghij-klmnopqrstuv",
      "process_time": 1820.5,
      "file_size": 125829120,
      "duration": 1245
    }
  ],
  "failed_videos": [],
  "statistics": {
    "total_videos": 5,
    "processed": 2,
    "skipped": 3,
    "failed": 0,
    "success_rate": 100.0,
    "total_time_seconds": 8122.5,
    "total_time_hours": 2.26,
    "average_time_per_video": 4061.25,
    "processing_rate": 0.88
  }
}
```

## Dependencies

### Core Python Libraries

- `asyncio`: Asynchronous programming support
- `concurrent.futures`: Parallel processing capabilities
- `json`: JSON data processing
- `argparse`: Command-line argument parsing
- `datetime`: Timestamp and SAS token expiry management
- `time`: Performance timing and polling intervals
- `logging`: Comprehensive logging system
- `pathlib`: Modern path handling
- `os`: File path operations

### Azure SDK Libraries

- `azure-storage-blob`: Blob storage operations with SAS token generation (sync and async)
- `azure-core`: Core Azure functionality and exceptions

### Video Indexer Libraries

- `VideoIndexerClient.VidClient`: Custom Video Indexer client for API interactions

### Third-Party Libraries

- `python-dotenv`: Environment variable management

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable                             | Default  | Description                                           |
| ------------------------------------ | -------- | ----------------------------------------------------- |
| `BLOB_CONN_STR`                      | Required | Azure Blob Storage connection string                  |
| `INPUT_CONTAINER`                    | Required | Container name for SCORM packages                     |
| `VIDEO_INDEXER_ACCESS_TOKEN`         | Required | Video Indexer API access token                        |
| `VIDEO_INDEXER_STORAGE_ACCOUNT_NAME` | Required | Storage account for Video Indexer                     |
| `VIDEO_INDEXER_LOCATION`             | Required | Azure region for Video Indexer                        |
| `VIDEO_INDEXER_ACCOUNT_ID`           | Required | Video Indexer account ID                              |
| `VIDEO_INDEXER_SUBSCRIPTION_KEY`     | Required | Azure subscription key                                |
| `VIDEO_INDEXER_RESOURCE_GROUP`       | Required | Resource group name                                   |
| `AZURE_SUBSCRIPTION_ID`              | Required | Azure subscription ID                                 |
| `MAX_WORKERS`                        | `3`      | Maximum parallel processing threads (lower for video) |
| `BATCH_SIZE`                         | `3`      | Videos per batch in async mode                        |
| `USE_ASYNC`                          | `true`   | Enable async processing for packages >2 videos        |
| `MAX_RETRIES`                        | `3`      | Retry attempts for failed video processing            |
| `RETRY_DELAY`                        | `5`      | Base delay between retries (seconds)                  |
| `POLL_INTERVAL`                      | `30`     | Seconds between status checks                         |
| `INDEXING_TIMEOUT`                   | `3600`   | Maximum wait time for video processing (1 hour)       |

## Video Processing Pipeline

### Upload and Processing

```python
def wait_for_video_indexing(self, video_id: str, video_indexer_client: VideoIndexerClient) -> Dict:
    """Poll Azure Video Indexer until video is processed"""
    while True:
        insights = video_indexer_client.get_video_index(video_id)
        state = insights.get("state", "Unknown")

        if state == "Processed":
            return insights
        elif state == "Failed":
            raise Exception("Video processing failed")

        time.sleep(POLL_INTERVAL)
```

### Insight Extraction

```python
def extract_key_insights(self, insights: Dict) -> Dict:
    """Extract key insights from full Video Indexer response"""
    key_insights = {
        "duration": insights.get("durationInSeconds", 0),
        "language": insights.get("sourceLanguage", "unknown"),
        "transcript": "",
        "keywords": [],
        "topics": [],
        "faces": [],
        "labels": [],
        "scenes": [],
        "ocr": [],
        "brands": []
    }
    # ... detailed extraction logic
```

## Performance Features

### Processing Modes

- **Async Mode**: For packages with >2 videos, uses asynchronous processing
- **Parallel Mode**: For smaller packages, uses ThreadPoolExecutor
- **Incremental Processing**: Automatically skips previously processed videos

### Long-Running Operations

- **Polling Strategy**: Efficient status checking with configurable intervals
- **Timeout Management**: Prevents indefinite waiting with 1-hour default timeout
- **Progress Tracking**: Real-time monitoring with estimated completion times

### Performance Monitoring

- Videos processed per hour
- Average processing time per video (including indexing wait time)
- Success/failure rates with detailed error tracking
- Processing efficiency metrics

## Error Handling

Comprehensive error handling includes:

- **API Rate Limits**: Automatic retry with exponential backoff
- **Video Processing Failures**: Graceful handling of Video Indexer errors
- **Network Timeouts**: Robust handling of long-running operations
- **File Access Issues**: Proper handling of inaccessible or corrupted videos
- **SAS Token Expiry**: Extended 4-hour tokens for long video processing

## Security Features

### SAS Token Management

```python
def get_blob_sas_url(self, blob_name: str) -> str:
    """Generate SAS URL with 4-hour expiry for video processing"""
    sas_token = generate_blob_sas(
        # ... configuration
        expiry=datetime.utcnow() + timedelta(hours=4)  # Extended for video processing
    )
```

### Access Control

- **Read-Only SAS Tokens**: Limited permissions for Video Indexer access
- **Extended Expiry**: 4-hour token lifetime for long video processing
- **Secure Upload**: Videos processed via secure URLs without local storage

## Integration Pipeline

This processor is part of the SCORM processing pipeline:

**Previous Stages**:

- [`scorm_extractor.py`](../1_extractor/scorm_extractor.py) - Package extraction
- [`text_files_extractor.py`](../2_text-processor/text_files_extractor.py) - Text processing
- [`azure_ai_doc_intel.py`](../3_pdf-processor/azure_ai_doc_intel.py) - PDF processing
- [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py) - Image processing
- [`azure_audio_extract.py`](../5_audio-processor/azure_audio_extract.py) - Audio processing

**Next Stage**:

- [`index_pipeline.py`](../7_azure-ai-index/index_pipeline.py) - AI indexing

## Advanced Usage

### Programmatic Integration

```python
from azure_vid_indexer import VideoProcessor

# Process a single package
processor = VideoProcessor("scorm-output/MyPackage")
video_files, manifest, skipped = get_video_files("scorm-output/MyPackage")

# Choose processing mode
if len(video_files) > 2:
    processed, failed = await processor.process_async_batches(video_files)
else:
    processed, failed = processor.process_parallel(video_files)

# Save results
unified_path, summary_path, transcript_path = processor.save_unified_insights()
report_path = processor.save_job_report()
```

### Custom Video Indexer Configuration

```python
# Modify VideoIndexerClient configuration
def create_video_indexer_client():
    client = VideoIndexerClient()
    # Custom configuration options
    client.set_language("en-US")
    client.enable_face_detection(True)
    client.enable_content_moderation(True)
    return client
```

## Monitoring and Logging

### Log Levels

- **INFO**: Processing progress, video upload status, completion metrics
- **WARNING**: Retry attempts, long processing times, non-critical errors
- **ERROR**: Processing failures, API errors, timeout issues
- **DEBUG**: Detailed Video Indexer interactions, polling status

### Key Metrics Tracked

- Processing time per video (including upload and indexing)
- Video Indexer service response times
- Success/failure rates with error categorization
- Insight extraction completeness and quality
- Progress tracking with accurate ETA calculations

## Troubleshooting

### Common Issues

1. **Long Processing Times**: Video indexing can take 10-60 minutes per video
2. **API Rate Limits**: Reduce `MAX_WORKERS` to 1-2 for Video Indexer limits
3. **Timeout Issues**: Increase `INDEXING_TIMEOUT` for very long videos
4. **Video Format Issues**: Ensure videos are in supported formats (MP4, MOV, AVI, etc.)
5. **Authentication Problems**: Verify Video Indexer credentials and permissions

### Performance Tuning

- **High Volume**: Process in small batches to avoid API limits
- **Large Videos**: Increase timeout values and polling intervals
- **Cost Optimization**: Monitor Video Indexer usage and billing
- **Quality vs Speed**: Balance insight depth with processing time

### Service Limits

- **Azure Video Indexer**: Limited concurrent processing per account
- **Video File Size**: 2GB maximum per video file
- **Processing Time**: Can take 10-60 minutes per video depending on length and complexity
- **Monthly Limits**: Based on Video Indexer subscription tier
