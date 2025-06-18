# SCORM Multi-Modal Extraction Pipeline

This repository contains scripts to automate the ingestion, extraction, normalization, and indexing of multi-modal content from SCORM ZIP packages stored in Azure Blob Storage. Outputs are normalized to JSON and tied back to the original SCORM package for downstream LLM-driven search.

---

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Environment Variables](#environment-variables)
4. [Installation](#installation)
5. [Directory Structure](#directory-structure)
6. [Usage](#usage)
7. [How It Works](#how-it-works)

   * [1. Discover SCORM ZIPs](#1-discover-scorm-zips)
   * [2. Unzip & List Files](#2-unzip--list-files)
   * [3. Dispatch Processing](#3-dispatch-processing)
   * [4. Normalize & Persist](#4-normalize--persist)
   * [5. Next Package](#5-next-package)
8. [Extending the Pipeline](#extending-the-pipeline)

---

## Overview

* **Input**: SCORM ZIP packages in Azure Blob Storage (`scorm-input` container)
* **Output**: JSON payloads in `scorm-output` container, one per file, under `<packageId>/<filePath>.json`
* **Processing**: HTML/XML/CSS/JS text, PDF layout, images OCR, audio speech-to-text, video transcript, plus embedding & index example

## Prerequisites

* Python 3.9+ environment
* Azure resources:

  * Storage Account (Blob Containers: `scorm-input`, `scorm-output`)
  * Document Intelligence (Form Recognizer v3)
  * Video Indexer account
  * Cognitive Search service & index
  * Speech service
* OpenAI API key for embeddings (optional)

## Environment Variables

Create a `.env` file at the project root (see `.env` template) with:

```dotenv
BLOB_CONN_STR=<Blob connection string>
INPUT_CONTAINER=scorm-input
OUTPUT_CONTAINER=scorm-output

DOCUMENT_INTELLIGENCE_ENDPOINT=https://<your_di_resource>.cognitiveservices.azure.com/

VI_SUBSCRIPTION_KEY=<video_indexer_subscription_key>
VI_LOCATION=<region_or_trial>
VI_ACCOUNT_ID=<video_indexer_account_id>

SEARCH_ENDPOINT=https://<search_service>.search.windows.net
SEARCH_INDEX=<your_index_name>

SPEECH_KEY=<speech_service_key>
SPEECH_REGION=<speech_service_region>

OPENAI_API_KEY=<openai_api_key>  # for embedding/index helper
```

## Installation

```bash
pip install -r requirements.txt
# if no requirements.txt, install:
# azure-identity azure-storage-blob azure-ai-documentintelligence azure-search-documents azure-cognitiveservices-speech video-indexer openai numpy beautifulsoup4
```

## Directory Structure

```
|-- orchestrator.py       # Lists ZIPs, unzips, invokes dispatch_blob
|-- scorm_processors.py   # dispatch_blob + all processor functions
|-- .env                  # environment variable definitions
|-- README.md             # this file
```

## Usage

1. Populate `.env` with your credentials and endpoints.
2. Upload up to 5 (or more) SCORM ZIPs into the `scorm-input` blob container.
3. Run the orchestrator:

   ```bash
   python orchestrator.py
   ```

4. Monitor Azure Blob `scorm-output` for JSON payloads.

## How It Works

### 1. Discover SCORM ZIPs

* `orchestrator.py` uses `BlobServiceClient` to list all blobs in `scorm-input`.
* Filters for `.zip` files representing SCORM packages.

### 2. Unzip & List Files

* For each ZIP blob:

  * Download to local temp file
  * Unzip into a temp directory
  * Walk the extracted tree to collect all file paths

### 3. Dispatch Processing

* For each extracted file path:

  * Call `dispatch_blob(package_id, blob_path)`
  * The function inspects file extension and routes to:

    * `process_text_blob` (HTML, XML, CSS, JS, JSON, TXT, XSD)
    * `process_pdf_blob` (PDF)
    * `process_image_blob` (PNG, JPG, SVG, etc.)
    * `process_audio_blob` (MP3, WAV, M4A via Speech-to-Text)
    * `process_video_blob` (MP4, MOV, etc. via Video Indexer)

### 4. Normalize & Persist

* Each processor:

  * Extracts text or transcript
  * Assembles a JSON payload:

    ```json
    {
      "packageId": "<zip-name>",
      "filePath": "<relative/path/to/file>",
      "content": "<extracted text>",
      "metadata": {"type": "<file-type>"}
    }
    ```

  * Uploads to `scorm-output` under `<packageId>/<filePath>.json`

### 5. Next Package

* Cleanup temp files/directories
* Repeat for the next ZIP in `scorm-input`
* All outputs maintain `packageId` linkage back to the original SCORM ZIP

## Extending the Pipeline

* **Batch processing**: group small text files into one function invocation
* **Error handling**: add try/catch in dispatch and processors with retries and DLQ
* **Indexing**: use `index_content()` helper in `scorm_processors.py` to embed+upload to Cognitive Search
* **Monitoring**: integrate Azure Functions, Service Bus, or Durable Functions for end-to-end orchestration

---

This pattern can be scaled to hundreds of SCORM packages or adapted to other multi-modal data lakes to make content GenAI-ready.
