# Azure SCORM Audio Extractor

This script processes audio files from an Azure Blob Storage SCORM package. It loads a manifest, extracts audio files (filtering using the "audio" category), downloads and converts the audio files to mono WAV (if needed), transcribes using Azure Cognitive Services Speech SDK, and generates an analysis with Azure OpenAI. Finally, the results are uploaded back to Azure Blob Storage or printed to the console in test mode.

## Features

- **Manifest Loading:** Retrieves a SCORM manifest from Azure Blob Storage based on a given prefix.
- **Audio Extraction:** Filters entries labeled as "audio" in the manifest.
- **Secure Access:** Generates SAS URLs to ensure secure temporary access to audio files.
- **Mono Conversion:** Converts MP3 (or stereo WAV) files to mono WAV format needed for accurate diarization.
- **Speech Transcription:** Uses the Azure Speech SDK to transcribe audio files.
- **LLM Analysis:** Uses Azure OpenAI to analyze the transcription and provide a detailed summary.
- **Results Storage:** Uploads the transcription and analysis as a JSON file back to Azure Blob Storage.
- **Test Mode:** Allows processing of a subset of audio files (using the `--test` option) and printing results to the console.

## Prerequisites

- **Python 3.8+**
- **Azure Blob Storage Account:** An account with your SCORM package and manifest uploaded.
- **Azure Speech Service:** You need a valid Azure Cognitive Services Speech resource.
- **Azure OpenAI Resource:** With an appropriate deployment (e.g., GPT-4o).
- **pydub & ffmpeg:**  
  - Install pydub with `pip install pydub`.
  - Install ffmpeg and ensure it’s on your system PATH. See [FFmpeg Download](https://ffmpeg.org/download.html).

## Environment Configuration

Create a `.env` file in the same directory as `azure_audio_extract.py` with the following environment variables:

```
BLOB_CONN_STR=your-azure-blob-connection-string
INPUT_CONTAINER=your-container-name
AZURE_OPENAI_ENDPOINT=https://your-openai-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-azure-openai-api-key
AZURE_OPENAI_CHAT_DEPLOYMENT_NAME=gpt-4o
SPEECH_KEY=your-azure-speech-key
SPEECH_ENDPOINT=your-azure-speech-endpoint
```

## Installation

1. **Clone or Copy:**  
   Clone this repository or copy `azure_audio_extract.py` to your project directory.

2. **Install Dependencies:**  
   Open your terminal and run:
   ```sh
   pip install python-dotenv azure-storage-blob azure-cognitiveservices-speech openai pydub
   ```

3. **Ensure FFmpeg is Installed:**  
   Download FFmpeg from [ffmpeg.org](https://ffmpeg.org/download.html) and make sure it is accessible on your PATH.

## Usage

### Process All Audio Files and Upload Results

Run the script with the appropriate prefix (which points to your SCORM package folder):
```sh
python azure_audio_extract.py --prefix scorm-output/YourPackageId
```
Replace `scorm-output/YourPackageId` with the path to your audio files and manifest.

### Test Mode

To process only the first N audio files and print the results to the console:
```sh
python azure_audio_extract.py --prefix scorm-output/YourPackageId --test 3
```
This will process the first 3 audio files from the manifest.

## How It Works

1. **Manifest Retrieval:**  
   The script loads the manifest (`<packageId>_manifest.json`) from the blob container using a designated prefix.

2. **Audio Entry Extraction:**  
   It filters the manifest to select files with the "audio" category.

3. **Secure SAS URL Generation:**  
   Each audio file has a SAS URL generated for temporary secure access.

4. **Downloading & Mono Conversion:**  
   The audio file (MP3 or WAV) is downloaded. MP3 files are converted to mono WAV, as required by the Azure Speech SDK for diarization. Stereo WAV files are similarly converted to mono.

5. **Transcription:**  
   The mono audio file is transcribed with Azure Speech Services.

6. **LLM Analysis:**  
   The transcription is analyzed with Azure OpenAI to generate a detailed summary.

7. **Results Upload:**  
   The transcription, analysis, and the SAS download URL are saved as a JSON file and uploaded back to Azure Blob Storage (unless running in test mode).

## Troubleshooting

- **Audio Conversion Issues:** Ensure FFmpeg is installed and on your PATH.
- **Authentication Errors:** Double-check all your environment variables in the `.env` file.
- **Incomplete Transcriptions:** Verify the audio file quality and conversion process.

---

This README should help you quickly get started with your Azure SCORM Audio Extractor.