# Azure Audio Processor

## Summary

The Azure Audio Processor is a sophisticated Python script that transcribes and analyzes audio content within SCORM packages using Azure Speech Services and Azure OpenAI. It processes audio files at scale with parallel and asynchronous processing capabilities, generating detailed transcriptions and AI-powered analysis that focuses on educational content, safety information, and learning objectives for AI indexing and knowledge management systems.

## Value Proposition

- **Professional Audio Transcription**: Leverages Azure Speech Services for high-quality speech-to-text conversion
- **AI-Powered Content Analysis**: Uses Azure OpenAI to analyze transcriptions for key educational concepts
- **Educational Content Focus**: Specifically tuned to identify training materials, safety information, and learning objectives
- **Scalable Processing**: Supports both parallel and asynchronous processing with configurable batch sizes
- **Smart Resumption**: Automatically skips previously processed audio files for efficient incremental processing
- **Multi-Format Support**: Handles MP3, WAV, and other common audio formats with automatic conversion
- **Unified Output**: Creates consolidated transcriptions and analyses for entire packages
- **Comprehensive Reporting**: Detailed processing reports with performance metrics and error tracking

## Azure Services Used

- **Azure Speech Services**: Professional-grade speech-to-text transcription with conversation transcriber
- **Azure OpenAI**: GPT-4o model for intelligent analysis of transcribed content
- **Azure Blob Storage**: Storage for input audio files and processed transcriptions with SAS token generation
- **Azure Storage SDK**: Both synchronous and asynchronous blob operations

## Architecture

The audio processor follows a sophisticated multi-stage pipeline:

1. **Package Discovery**: Identifies audio files from SCORM package manifests
2. **Smart Filtering**: Skips previously processed audio files for efficient incremental updates
3. **Audio Download**: Securely downloads audio files using SAS URLs
4. **Format Conversion**: Converts audio to mono WAV format for optimal transcription
5. **Speech Transcription**: Uses Azure Speech Services with conversation transcriber
6. **AI Analysis**: Analyzes transcriptions using Azure OpenAI for educational insights
7. **Unified Consolidation**: Creates package-level consolidated transcriptions and analyses
8. **Performance Tracking**: Monitors processing rates and provides detailed reporting

## Audio Processing Features

### Transcription Capabilities

- **High-Quality Speech-to-Text**: Azure Speech Services with conversation transcriber
- **Speaker Diarization**: Identifies different speakers in conversations and meetings
- **Multi-Language Support**: Configurable language settings (default: en-US)
- **Format Flexibility**: Automatic conversion from various audio formats to optimal WAV

### AI Analysis Features

- **Educational Content Focus**: Identifies key concepts, learning objectives, and training materials
- **Safety Information Extraction**: Highlights safety procedures, warnings, and compliance information
- **Content Summarization**: Creates detailed summaries of main points and topics
- **Procedural Information**: Extracts step-by-step processes and instructions

### Processing Optimizations

- **Audio Format Conversion**: Automatic mono WAV conversion using pydub
- **Memory Management**: Efficient temporary file handling with automatic cleanup
- **Rate Limiting**: Built-in delays to respect Azure service limits
- **Retry Logic**: Exponential backoff for transient failures

## How to Use

### Prerequisites

1. Completed SCORM package extraction using [`scorm_extractor.py`](../1_extractor/scorm_extractor.py)
2. Azure Speech Services resource provisioned
3. Azure OpenAI service with GPT-4o deployment
4. Azure Blob Storage with SCORM packages
5. Python 3.8+ environment with required dependencies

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

   # Azure Speech Services
   SPEECH_KEY=your_speech_service_key
   SPEECH_ENDPOINT=https://your-region.api.cognitive.microsoft.com/

   # Azure OpenAI
   AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
   AZURE_OPENAI_API_KEY=your_api_key
   AZURE_OPENAI_CHAT_DEPLOYMENT_NAME=gpt-4o

   # Processing Configuration
   MAX_WORKERS=4          # Lower for audio due to memory usage
   BATCH_SIZE=5           # Audio files per batch (async mode)
   USE_ASYNC=true         # Enable async for packages >5 audio files
   MAX_RETRIES=3          # Retry attempts for failed audio processing
   RETRY_DELAY=2          # Delay between retries (seconds)
   RATE_LIMIT_DELAY=0.5   # Delay between API calls (seconds)
   ```

### Command Line Usage

**Test Connection**:

```bash
python azure_audio_extract.py --test-connection
```

**Process Single Package**:

```bash
python azure_audio_extract.py --prefix scorm-output/PackageName
```

**Process All Packages**:

```bash
python azure_audio_extract.py --all
```

**Test Mode (Process First N Audio Files)**:

```bash
python azure_audio_extract.py --prefix scorm-output/PackageName --test 3
```

**Force Reprocess All Audio Files**:

```bash
python azure_audio_extract.py --prefix scorm-output/PackageName --force
```

**Process All Packages in Batches**:

```bash
python azure_audio_extract.py --all --batch 2
```

**List Available Packages**:

```bash
python azure_audio_extract.py
```

### Output Structure

The script creates comprehensive audio analysis files in Azure Blob Storage:

```
scorm-output/
├── package1/
│   ├── package1_manifest.json                    # Original manifest
│   ├── package1_all_audio_transcriptions.json    # Unified full transcriptions
│   ├── package1_audio_transcriptions_summary.json # Summary transcriptions only
│   ├── package1_audio_transcriptions_text.json   # Combined text format
│   ├── package1_audio_processing_report_latest.json
│   └── package1_audio_processing_report_20250625_143022.json
├── package2/
│   └── ...
└── audio_processing_master_report_20250625_143022.json
```

#### Unified Audio Transcriptions Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "total_audio_files": 8,
  "new_this_run": 3,
  "previously_processed": 5,
  "audio_files": {
    "audio/training-session.mp3": {
      "path": "audio/training-session.mp3",
      "transcript": "Welcome to the safety training session. Today we will cover proper use of personal protective equipment. First, let's discuss hard hats and their importance in construction zones...",
      "analysis": "This training session focuses on workplace safety and PPE requirements. Key topics include: 1) Hard hat usage and selection criteria, 2) Safety glasses and eye protection standards, 3) Steel-toed boots and foot protection, 4) High-visibility clothing requirements. The session emphasizes OSHA compliance and proper equipment inspection procedures.",
      "duration_seconds": 320,
      "file_size": 5242880,
      "processed_at": "2025-06-25T14:30:22Z"
    },
    "narration/module-intro.wav": {
      "path": "narration/module-intro.wav",
      "transcript": "This module introduces hazardous material handling procedures. You will learn identification, storage, and emergency response protocols...",
      "analysis": "Educational module introduction covering hazardous material management. Main learning objectives: 1) Material identification using SDS sheets, 2) Proper storage protocols and segregation, 3) Emergency response procedures for spills and exposure, 4) Required documentation and reporting. Emphasizes regulatory compliance and safety best practices.",
      "duration_seconds": 145,
      "file_size": 2896000,
      "processed_at": "2025-06-25T14:30:45Z"
    }
  }
}
```

#### Summary Transcriptions Format

```json
{
  "package_id": "PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "total_audio_files": 8,
  "new_this_run": 3,
  "transcriptions": {
    "audio/training-session.mp3": {
      "transcript": "Welcome to the safety training session...",
      "analysis": "This training session focuses on workplace safety..."
    },
    "narration/module-intro.wav": {
      "transcript": "This module introduces hazardous material...",
      "analysis": "Educational module introduction covering..."
    }
  }
}
```

#### Combined Text Format

```json
{
  "package_id": "PackageName",
  "extraction_date": "2025-06-25T14:30:22Z",
  "combined_text": "=== AUDIO FILE: audio/training-session.mp3 ===\nTRANSCRIPT:\nWelcome to the safety training session...\nANALYSIS:\nThis training session focuses on workplace safety...\n\n=== AUDIO FILE: narration/module-intro.wav ===\nTRANSCRIPT:\nThis module introduces hazardous material...\nANALYSIS:\nEducational module introduction covering...\n\n"
}
```

#### Job Report Format

```json
{
  "package_id": "PackageName",
  "prefix": "scorm-output/PackageName",
  "start_time": "2025-06-25T14:30:00Z",
  "end_time": "2025-06-25T14:45:22Z",
  "previously_processed": 5,
  "skipped": 5,
  "processed_files": [
    {
      "path": "audio/training-session.mp3",
      "process_time": 45.2,
      "transcript_length": 1250,
      "analysis_length": 420
    }
  ],
  "failed_files": [],
  "statistics": {
    "total_files": 8,
    "processed": 3,
    "skipped": 5,
    "failed": 0,
    "success_rate": 100.0,
    "total_time_seconds": 922.5,
    "average_time_per_file": 307.5,
    "processing_rate": 0.0033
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
- `time`: Performance timing and rate limiting
- `logging`: Comprehensive logging system
- `pathlib`: Modern path handling
- `tempfile`: Temporary file management for audio conversion

### Azure SDK Libraries

- `azure-storage-blob`: Blob storage operations with SAS token generation (sync and async)
- `azure-core`: Core Azure functionality and exceptions
- `azure-cognitiveservices-speech`: Azure Speech Services SDK for transcription

### AI and Audio Libraries

- `openai`: Azure OpenAI client for content analysis (sync and async)
- `pydub`: Audio format conversion and processing

### Third-Party Libraries

- `python-dotenv`: Environment variable management

All dependencies are listed in [`requirements.txt`](../requirements.txt).

## Configuration Options

| Variable                            | Default  | Description                                           |
| ----------------------------------- | -------- | ----------------------------------------------------- |
| `BLOB_CONN_STR`                     | Required | Azure Blob Storage connection string                  |
| `INPUT_CONTAINER`                   | Required | Container name for SCORM packages                     |
| `SPEECH_KEY`                        | Required | Azure Speech Services subscription key                |
| `SPEECH_ENDPOINT`                   | Required | Azure Speech Services endpoint                        |
| `AZURE_OPENAI_ENDPOINT`             | Required | Azure OpenAI service endpoint                         |
| `AZURE_OPENAI_API_KEY`              | Required | Azure OpenAI API key                                  |
| `AZURE_OPENAI_CHAT_DEPLOYMENT_NAME` | `gpt-4o` | OpenAI model deployment name                          |
| `MAX_WORKERS`                       | `4`      | Maximum parallel processing threads (lower for audio) |
| `BATCH_SIZE`                        | `5`      | Audio files per batch in async mode                   |
| `USE_ASYNC`                         | `true`   | Enable async processing for packages >5 audio files   |
| `MAX_RETRIES`                       | `3`      | Retry attempts for failed audio processing            |
| `RETRY_DELAY`                       | `2`      | Base delay between retries (seconds)                  |
| `RATE_LIMIT_DELAY`                  | `0.5`    | Delay between API calls to avoid rate limiting        |

## Audio Processing Pipeline

### Transcription Process

```python
def transcribe_audio(self, audio_filepath: str) -> str:
    """Transcribe using Azure Speech SDK with conversation transcriber"""
    speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, endpoint=SPEECH_ENDPOINT)
    speech_config.speech_recognition_language = "en-US"
    speech_config.set_property(
        property_id=speechsdk.PropertyId.SpeechServiceResponse_DiarizeIntermediateResults,
        value='true'  # Enable speaker diarization
    )
```

### AI Analysis Prompting

```
System: You are an assistant that analyzes audio transcriptions from educational
and training content. Focus on key concepts, safety information, and learning objectives.

User: Please analyze the following transcription and provide a detailed summary
including key topics, main points, and any safety or procedural information mentioned:
[TRANSCRIPTION]
```

### Audio Conversion

```python
def convert_to_mono_wav(self, audio_path: str) -> str:
    """Convert audio to mono WAV format for optimal transcription"""
    audio = AudioSegment.from_file(audio_path)
    if audio.channels != 1:
        audio = audio.set_channels(1)  # Convert to mono
    audio.export(wav_path, format="wav")
```

## Performance Features

### Processing Modes

- **Async Mode**: For packages with >5 audio files, uses asynchronous processing
- **Parallel Mode**: For smaller packages, uses ThreadPoolExecutor
- **Incremental Processing**: Automatically skips previously processed audio files

### Memory Management

- **Temporary File Cleanup**: Automatic cleanup of downloaded and converted audio files
- **Stream Processing**: Downloads audio files only when needed
- **Format Optimization**: Converts to mono WAV for efficient transcription

### Performance Monitoring

- Audio files processed per second
- Average processing time per audio file
- Success/failure rates with detailed error tracking
- Progress tracking with ETA calculations

## Error Handling

Comprehensive error handling includes:

- **Audio Format Issues**: Automatic format conversion with fallback options
- **Speech Service Limits**: Rate limiting and retry logic for transcription API
- **Network Timeouts**: Graceful handling of Azure service timeouts
- **File Corruption**: Safe processing of corrupted or invalid audio files
- **Memory Management**: Proper cleanup of temporary files in all scenarios

## Integration Pipeline

This processor is part of the SCORM processing pipeline:

**Previous Stages**:

- [`scorm_extractor.py`](../1_extractor/scorm_extractor.py) - Package extraction
- [`text_files_extractor.py`](../2_text-processor/text_files_extractor.py) - Text processing
- [`azure_ai_doc_intel.py`](../3_pdf-processor/azure_ai_doc_intel.py) - PDF processing
- [`azure_image_extract.py`](../4_image-processor/azure_image_extract.py) - Image processing

**Next Stages**:

- [`azure_vid_indexer.py`](../6_video-processor/azure_vid_indexer.py) - Video processing
- [`index_pipeline.py`](../7_azure-ai-index/index_pipeline.py) - AI indexing

## Advanced Usage

### Programmatic Integration

```python
from azure_audio_extract import AudioProcessor

# Process a single package
processor = AudioProcessor("scorm-output/MyPackage")
audio_files, manifest, skipped = get_audio_files("scorm-output/MyPackage")

# Choose processing mode
if len(audio_files) > 5:
    processed, failed = await processor.process_async_batches(audio_files)
else:
    processed, failed = processor.process_parallel(audio_files)

# Save results
unified_path, summary_path, text_path = processor.save_unified_transcriptions()
report_path = processor.save_job_report()
```

### Custom Speech Configuration

```python
# Modify transcribe_audio for custom speech settings
speech_config.speech_recognition_language = "es-ES"  # Spanish
speech_config.set_property(
    speechsdk.PropertyId.SpeechServiceConnection_RecoLanguage,
    "es-ES,en-US"  # Multi-language support
)
```

## Monitoring and Logging

### Log Levels

- **INFO**: Processing progress, completion status, performance metrics
- **WARNING**: Retry attempts, conversion issues, non-critical errors
- **ERROR**: Processing failures, API errors, file corruption
- **DEBUG**: Detailed processing information, temporary file management

### Key Metrics Tracked

- Processing time per audio file and overall
- Transcription accuracy and quality indicators
- Success/failure rates with error categorization
- Memory usage during audio conversion
- API call efficiency for both Speech and OpenAI services

## Troubleshooting

### Common Issues

1. **Audio Format Problems**: Install additional codecs or use `--force` for reprocessing
2. **Speech Service Limits**: Reduce `MAX_WORKERS` and increase `RATE_LIMIT_DELAY`
3. **Memory Issues**: Lower `BATCH_SIZE` and ensure adequate disk space for conversions
4. **Long Processing Times**: Audio transcription is inherently slower than other content types
5. **Network Timeouts**: Increase `MAX_RETRIES` and `RETRY_DELAY`

### Performance Tuning

- **High Volume**: Balance `MAX_WORKERS` with Speech Service rate limits
- **Large Audio Files**: Ensure adequate disk space for temporary conversions
- **Cost Optimization**: Monitor Speech Service and OpenAI usage
- **Quality vs Speed**: Adjust analysis prompt complexity and max_tokens

### Service Limits

- **Azure Speech Services**: Varies by subscription tier (typically 5-20 concurrent)
- **Audio File Size**: 200MB maximum per file
- **Processing Time**: Up to 10 minutes per audio file depending on length
- **OpenAI Analysis**: Standard GPT-4o rate limits apply
