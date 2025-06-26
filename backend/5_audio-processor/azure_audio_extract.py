import os
import time
import json
import argparse
import tempfile
import asyncio
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import logging
from pathlib import Path

from dotenv import load_dotenv
import azure.cognitiveservices.speech as speechsdk
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from openai import AzureOpenAI, AsyncAzureOpenAI
from pydub import AudioSegment

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Reduce Azure SDK logging noise
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

# ──────────── Load .env & Azure best practice ─────────────────
# Look for .env file in multiple locations
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent.parent  # Go up to SCORMScopeAI directory

# Try to load from project root first, then current directory
env_path = project_root / '.env'
if env_path.exists():
    load_dotenv(env_path)
    logger.info(f"Loaded .env from: {env_path}")
else:
    # Try current directory
    env_path = Path('.env')
    if env_path.exists():
        load_dotenv(env_path)
        logger.info(f"Loaded .env from: {env_path}")
    else:
        # Try to find .env by walking up directories
        search_dir = current_dir
        while search_dir != search_dir.parent:
            env_candidate = search_dir / '.env'
            if env_candidate.exists():
                load_dotenv(env_candidate)
                logger.info(f"Loaded .env from: {env_candidate}")
                break
            search_dir = search_dir.parent
        else:
            logger.warning("No .env file found in any parent directory")

BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4o")
AZURE_OPENAI_API_VERSION = "2024-02-15-preview"
SPEECH_KEY = os.getenv("SPEECH_KEY")
SPEECH_ENDPOINT = os.getenv("SPEECH_ENDPOINT")

# Performance tuning parameters
MAX_WORKERS = 4  # Lower for audio processing due to memory usage
BATCH_SIZE = 5
USE_ASYNC = os.getenv("USE_ASYNC", "true").lower() == "true"
MAX_RETRIES = 3
RETRY_DELAY = 2
RATE_LIMIT_DELAY = 0.5  # Delay between API calls

# Debug logging for environment variables (without exposing secrets)
logger.debug(f"BLOB_CONN_STR present: {bool(BLOB_CONN_STR)}")
logger.debug(f"INPUT_CONTAINER: {INPUT_CONTAINER}")
logger.debug(f"AZURE_OPENAI_ENDPOINT present: {bool(AZURE_OPENAI_ENDPOINT)}")
logger.debug(f"SPEECH_KEY present: {bool(SPEECH_KEY)}")

if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, SPEECH_KEY, SPEECH_ENDPOINT]):
    missing = []
    if not BLOB_CONN_STR: missing.append("BLOB_CONN_STR")
    if not INPUT_CONTAINER: missing.append("INPUT_CONTAINER") 
    if not AZURE_OPENAI_ENDPOINT: missing.append("AZURE_OPENAI_ENDPOINT")
    if not AZURE_OPENAI_API_KEY: missing.append("AZURE_OPENAI_API_KEY")
    if not SPEECH_KEY: missing.append("SPEECH_KEY")
    if not SPEECH_ENDPOINT: missing.append("SPEECH_ENDPOINT")
    raise RuntimeError(f"Missing environment variables: {', '.join(missing)}\n"
                      f"Please ensure .env file exists at {project_root / '.env'} or in current directory")

# Initialize clients with error handling
try:
    blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
    container = blob_service.get_container_client(INPUT_CONTAINER)
    
    # Test the connection
    if not container.exists():
        raise RuntimeError(f"Container '{INPUT_CONTAINER}' does not exist or is not accessible")
        
except Exception as e:
    logger.error(f"Failed to initialize Azure Blob Storage client: {e}")
    logger.error("Please check:")
    logger.error("1. BLOB_CONN_STR is correct and has proper permissions")
    logger.error("2. INPUT_CONTAINER name is correct")
    logger.error("3. Your network/firewall allows access to Azure Storage")
    raise

# OpenAI client factory for thread safety
def create_openai_client():
    return AzureOpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
        azure_endpoint=AZURE_OPENAI_ENDPOINT,
    )

# Async OpenAI client for async operations
async_openai_client = AsyncAzureOpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION,
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
)

class AudioProcessor:
    """Optimized audio processor with batching and parallel processing"""
    
    def __init__(self, prefix: str):
        self.prefix = prefix.rstrip("/")
        self.package_id = os.path.basename(self.prefix)
        self.processed_count = 0
        self.failed_count = 0
        self.skipped_count = 0
        self.start_time = time.time()
        self.all_transcriptions = {}  # Collect all transcriptions for unified output
        self.previously_processed = 0
        
        # Load existing transcriptions if available
        self._load_existing_transcriptions()
        
        self.job_report = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "start_time": datetime.utcnow().isoformat() + "Z",
            "previously_processed": self.previously_processed,
            "skipped": self.skipped_count,
            "processed_files": [],
            "failed_files": [],
            "statistics": {}
        }
    
    def _load_existing_transcriptions(self):
        """Load previously processed transcriptions"""
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_audio_transcriptions.json"
        try:
            unified_client = container.get_blob_client(unified_blob_name)
            unified_data = json.loads(unified_client.download_blob().readall())
            self.all_transcriptions = unified_data.get("audio_files", {})
            self.previously_processed = len(self.all_transcriptions)
            logger.info(f"Loaded {self.previously_processed} existing transcriptions")
        except ResourceNotFoundError:
            logger.info("No existing transcriptions found")
        
    def log_progress(self, total: int, message: str = ""):
        """Log processing progress"""
        elapsed = time.time() - self.start_time
        rate = self.processed_count / elapsed if elapsed > 0 else 0
        remaining = total - self.processed_count - self.skipped_count
        eta = remaining / rate if rate > 0 else 0
        
        logger.info(f"Progress: {self.processed_count + self.skipped_count}/{total} "
                   f"(New: {self.processed_count}, Skipped: {self.skipped_count}, Failed: {self.failed_count}) "
                   f"Rate: {rate:.1f} audio/sec "
                   f"ETA: {eta:.0f}s {message}")

    
    def get_blob_sas_url(self, blob_name: str) -> str:
        """Generate SAS URL for blob"""
        sas_token = generate_blob_sas(
            account_name=blob_service.account_name,
            container_name=container.container_name,
            blob_name=blob_name,
            account_key=blob_service.credential.account_key,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.utcnow() + timedelta(hours=2)
        )
        return f"https://{blob_service.account_name}.blob.core.windows.net/{container.container_name}/{blob_name}?{sas_token}"
    
    def convert_to_mono_wav(self, audio_path: str) -> str:
        """Convert audio to mono WAV format"""
        wav_path = audio_path.replace(os.path.splitext(audio_path)[1], '_mono.wav')
        audio = AudioSegment.from_file(audio_path)
        
        # Convert to mono if needed
        if audio.channels != 1:
            audio = audio.set_channels(1)
        
        audio.export(wav_path, format="wav")
        logger.debug(f"Converted to mono WAV: {audio_path} -> {wav_path}")
        return wav_path
    
    def transcribe_audio(self, audio_filepath: str) -> str:
        """Transcribe audio using Azure Speech SDK"""
        speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, endpoint=SPEECH_ENDPOINT)
        speech_config.speech_recognition_language = "en-US"
        speech_config.set_property(
            property_id=speechsdk.PropertyId.SpeechServiceResponse_DiarizeIntermediateResults, 
            value='true'
        )
        
        audio_config = speechsdk.audio.AudioConfig(filename=audio_filepath)
        conversation_transcriber = speechsdk.transcription.ConversationTranscriber(
            speech_config=speech_config, 
            audio_config=audio_config
        )
        
        transcribing_stop = False
        transcript_lines = []
        
        def transcribed_cb(evt: speechsdk.SpeechRecognitionEventArgs):
            if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech:
                transcript_lines.append(evt.result.text)
            elif evt.result.reason == speechsdk.ResultReason.NoMatch:
                logger.debug(f"No match: {evt.result.no_match_details}")
        
        def stop_cb(evt: speechsdk.SessionEventArgs):
            nonlocal transcribing_stop
            transcribing_stop = True
        
        conversation_transcriber.transcribed.connect(transcribed_cb)
        conversation_transcriber.session_stopped.connect(stop_cb)
        conversation_transcriber.canceled.connect(stop_cb)
        
        conversation_transcriber.start_transcribing_async()
        while not transcribing_stop:
            time.sleep(0.5)
        conversation_transcriber.stop_transcribing_async()
        
        return " ".join(transcript_lines)
    
    async def analyze_transcription_async(self, transcript: str) -> str:
        """Asynchronously analyze transcription using Azure OpenAI"""
        try:
            resp = await async_openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": "You are an assistant that analyzes audio transcriptions from educational and training content. Focus on key concepts, safety information, and learning objectives."},
                    {"role": "user", "content": f"Please analyze the following transcription and provide a detailed summary including key topics, main points, and any safety or procedural information mentioned:\n\n{transcript}"}
                ],
                max_tokens=500,
                temperature=0.2
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error analyzing transcription: {e}")
            raise
    
    def analyze_transcription_sync(self, transcript: str, openai_client: AzureOpenAI) -> str:
        """Synchronously analyze transcription using Azure OpenAI"""
        try:
            resp = openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": "You are an assistant that analyzes audio transcriptions from educational and training content. Focus on key concepts, safety information, and learning objectives."},
                    {"role": "user", "content": f"Please analyze the following transcription and provide a detailed summary including key topics, main points, and any safety or procedural information mentioned:\n\n{transcript}"}
                ],
                max_tokens=500,
                temperature=0.2
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error analyzing transcription: {e}")
            raise
    
    async def process_audio_async(self, audio_entry: Dict) -> Tuple[str, bool, Dict]:
        """Process a single audio file asynchronously"""
        rel_path = audio_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        for attempt in range(MAX_RETRIES):
            local_audio = None
            wav_audio = None
            
            try:
                # Download audio asynchronously
                async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
                    async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
                    blob_client = async_container.get_blob_client(blob_path)
                    
                    download_stream = await blob_client.download_blob()
                    audio_bytes = await download_stream.readall()
                
                # Save to temporary file
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(rel_path)[1])
                with open(temp_file.name, "wb") as f:
                    f.write(audio_bytes)
                local_audio = temp_file.name
                
                # Convert to mono WAV
                wav_audio = self.convert_to_mono_wav(local_audio)
                
                # Transcribe (synchronous - Speech SDK doesn't have async support)
                transcript = self.transcribe_audio(wav_audio)
                
                # Add rate limiting delay
                await asyncio.sleep(RATE_LIMIT_DELAY)
                
                # Analyze transcription asynchronously
                analysis = await self.analyze_transcription_async(transcript)
                
                # Store the results
                self.all_transcriptions[rel_path] = {
                    "path": rel_path,
                    "transcript": transcript,
                    "analysis": analysis,
                    "size": audio_entry.get("size", 0),
                    "duration": audio_entry.get("duration", None),
                    "processed_at": datetime.utcnow().isoformat() + "Z",
                    "sas_url": self.get_blob_sas_url(blob_path)
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_files"].append({
                    "path": rel_path,
                    "process_time": process_time,
                    "transcript_length": len(transcript),
                    "analysis_length": len(analysis)
                })
                
                return rel_path, True, {
                    "transcript": transcript,
                    "analysis": analysis,
                    "process_time": process_time
                }
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    await asyncio.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_files"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time
                    })
                    
                    return rel_path, False, {"error": str(e)}
                    
            finally:
                # Clean up temporary files
                if local_audio and os.path.exists(local_audio):
                    os.remove(local_audio)
                if wav_audio and os.path.exists(wav_audio):
                    os.remove(wav_audio)
    
    def process_audio_sync(self, audio_entry: Dict, openai_client: AzureOpenAI) -> Tuple[str, bool, Dict]:
        """Process a single audio file synchronously with retry logic"""
        rel_path = audio_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        for attempt in range(MAX_RETRIES):
            local_audio = None
            wav_audio = None
            
            try:
                # Download audio
                blob_client = container.get_blob_client(blob_path)
                audio_bytes = blob_client.download_blob().readall()
                
                # Save to temporary file
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(rel_path)[1])
                with open(temp_file.name, "wb") as f:
                    f.write(audio_bytes)
                local_audio = temp_file.name
                
                # Convert to mono WAV
                wav_audio = self.convert_to_mono_wav(local_audio)
                
                # Transcribe
                transcript = self.transcribe_audio(wav_audio)
                
                # Add rate limiting delay
                time.sleep(RATE_LIMIT_DELAY)
                
                # Analyze transcription
                analysis = self.analyze_transcription_sync(transcript, openai_client)
                
                # Store the results
                self.all_transcriptions[rel_path] = {
                    "path": rel_path,
                    "transcript": transcript,
                    "analysis": analysis,
                    "size": audio_entry.get("size", 0),
                    "duration": audio_entry.get("duration", None),
                    "processed_at": datetime.utcnow().isoformat() + "Z",
                    "sas_url": self.get_blob_sas_url(blob_path)
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_files"].append({
                    "path": rel_path,
                    "process_time": process_time,
                    "transcript_length": len(transcript),
                    "analysis_length": len(analysis)
                })
                
                return rel_path, True, {
                    "transcript": transcript,
                    "analysis": analysis,
                    "process_time": process_time
                }
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_files"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time
                    })
                    
                    return rel_path, False, {"error": str(e)}
                    
            finally:
                # Clean up temporary files
                if local_audio and os.path.exists(local_audio):
                    os.remove(local_audio)
                if wav_audio and os.path.exists(wav_audio):
                    os.remove(wav_audio)
    
    async def process_batch_async(self, audio_batch: List[Dict], total: int):
        """Process a batch of audio files asynchronously"""
        tasks = []
        
        for audio_entry in audio_batch:
            task = self.process_audio_async(audio_entry)
            tasks.append(task)
        
        # Process all tasks in the batch
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log progress
        self.log_progress(total)
        
        return results
    
    def process_parallel(self, audio_files: List[Dict]):
        """Process audio files in parallel using ThreadPoolExecutor"""
        total = len(audio_files)
        logger.info(f"Processing {total} audio files using {MAX_WORKERS} workers")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Create an OpenAI client for each worker
            openai_client = create_openai_client()
            
            # Submit all tasks
            future_to_audio = {
                executor.submit(self.process_audio_sync, audio_entry, openai_client): audio_entry
                for audio_entry in audio_files
            }
            
            # Process completed tasks
            for future in as_completed(future_to_audio):
                try:
                    rel_path, success, details = future.result()
                    if success:
                        logger.debug(f"Completed: {rel_path}")
                    
                    # Log progress
                    self.log_progress(total)
                        
                except Exception as e:
                    logger.error(f"Task failed: {str(e)}")
        
        return self.processed_count, self.failed_count
    
    async def process_async_batches(self, audio_files: List[Dict]):
        """Process audio files in batches asynchronously"""
        total = len(audio_files)
        logger.info(f"Processing {total} audio files asynchronously in batches of {BATCH_SIZE}")
        
        # Process in batches
        for i in range(0, total, BATCH_SIZE):
            batch = audio_files[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
            
            logger.info(f"Processing batch {batch_num}/{total_batches}")
            await self.process_batch_async(batch, total)
        
        return self.processed_count, self.failed_count
    
 def save_unified_transcriptions(self):
        """Save all audio transcriptions to a single unified JSON file"""
        # Create unified transcription file (includes both old and new)
        unified_data = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_audio_files": len(self.all_transcriptions),
            "new_this_run": self.processed_count,
            "previously_processed": self.previously_processed,
            "audio_files": self.all_transcriptions
        }
        
        # Save unified transcriptions
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_audio_transcriptions.json"
        logger.info(f"Saving unified transcriptions to: {unified_blob_name}")
        logger.info(f"  Total audio files: {len(self.all_transcriptions)}")
        logger.info(f"  New this run: {self.processed_count}")
        logger.info(f"  Previously processed: {self.previously_processed}")
        
        unified_client = container.get_blob_client(unified_blob_name)
        unified_client.upload_blob(
            json.dumps(unified_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        # Create a summary version with just transcripts and analyses
        summary_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_audio_files": len(self.all_transcriptions),
            "new_this_run": self.processed_count,
            "transcriptions": {}
        }
        
        for path, data in self.all_transcriptions.items():
            summary_data["transcriptions"][path] = {
                "transcript": data["transcript"],
                "analysis": data["analysis"]
            }
        
        summary_blob_name = f"{self.prefix}/{self.package_id}_audio_transcriptions_summary.json"
        summary_client = container.get_blob_client(summary_blob_name)
        summary_client.upload_blob(
            json.dumps(summary_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        logger.info(f"Saved summary transcriptions to: {summary_blob_name}")
        
        # Create combined text for easy consumption
        combined_text = []
        for path, data in self.all_transcriptions.items():
            combined_text.append(f"=== AUDIO FILE: {path} ===\n")
            combined_text.append(f"TRANSCRIPT:\n{data['transcript']}\n")
            combined_text.append(f"ANALYSIS:\n{data['analysis']}\n\n")
        
        text_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "combined_text": "\n".join(combined_text)
        }
        
        text_blob_name = f"{self.prefix}/{self.package_id}_audio_transcriptions_text.json"
        text_client = container.get_blob_client(text_blob_name)
        text_client.upload_blob(
            json.dumps(text_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        return unified_blob_name, summary_blob_name, text_blob_name

def save_job_report(self):
    """Save job report to blob storage"""
    # Calculate statistics
    elapsed = time.time() - self.start_time
    
    self.job_report["end_time"] = datetime.utcnow().isoformat() + "Z"
    self.job_report["statistics"] = {
        "total_files": self.processed_count + self.failed_count + self.skipped_count,
        "processed": self.processed_count,
        "skipped": self.skipped_count,
        "failed": self.failed_count,
        "success_rate": (self.processed_count / (self.processed_count + self.failed_count) * 100) 
                        if (self.processed_count + self.failed_count) > 0 else 0,
        "total_time_seconds": elapsed,
        "average_time_per_file": elapsed / self.processed_count if self.processed_count > 0 else 0,
        "processing_rate": self.processed_count / elapsed if elapsed > 0 else 0
    }
    
    # Save report
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    report_blob_name = f"{self.prefix}/{self.package_id}_audio_processing_report_{timestamp}.json"
    
    logger.info(f"Saving job report to: {report_blob_name}")
    
    report_client = container.get_blob_client(report_blob_name)
    report_client.upload_blob(
        json.dumps(self.job_report, indent=2),
        overwrite=True
    )
    
    # Also save a latest report for easy access
    latest_report_name = f"{self.prefix}/{self.package_id}_audio_processing_report_latest.json"
    latest_client = container.get_blob_client(latest_report_name)
    latest_client.upload_blob(
        json.dumps(self.job_report, indent=2),
        overwrite=True
    )
    
    return report_blob_name


def get_audio_files(prefix: str, force_reprocess: bool = False) -> Tuple[List[Dict], Dict, int]:
    """Get audio files from manifest, filtering out already processed ones"""
    # Download manifest
    manifest_blob = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    logger.info(f"Downloading manifest: {manifest_blob}")
    
    try:
        manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
        manifest = json.loads(manifest_data)
    except ResourceNotFoundError:
        logger.error(f"Manifest not found: {manifest_blob}")
        return [], {}, 0
    except Exception as e:
        logger.error(f"Error downloading manifest: {e}")
        return [], {}, 0
    
    # Filter audio files
    files = manifest.get("files", [])
    all_audio_files = [f for f in files if f.get("category", "") == "audio"]
    
    if force_reprocess:
        logger.info(f"Force mode: Will reprocess all {len(all_audio_files)} audio files")
        return all_audio_files, manifest, 0
    
    # Check for existing processed audio
    package_id = os.path.basename(prefix)
    processed_audio = set()
    
    # Check if unified transcriptions file exists
    unified_blob_name = f"{prefix}/{package_id}_all_audio_transcriptions.json"
    try:
        unified_client = container.get_blob_client(unified_blob_name)
        unified_data = json.loads(unified_client.download_blob().readall())
        processed_audio = set(unified_data.get("audio_files", {}).keys())
        logger.info(f"Found {len(processed_audio)} previously processed audio files")
    except ResourceNotFoundError:
        logger.info("No previous processing found, will process all audio files")
    
    # Filter out already processed audio
    audio_files = [
        f for f in all_audio_files 
        if f.get("path") not in processed_audio
    ]
    
    skipped_count = len(all_audio_files) - len(audio_files)
    if skipped_count > 0:
        logger.info(f"Skipping {skipped_count} already processed audio files")
    
    logger.info(f"Found {len(audio_files)} new audio files to process")
    return audio_files, manifest, skipped_count


def process_multiple_packages(package_prefixes: List[str], force_reprocess: bool = False):
    """Process multiple SCORM packages"""
    logger.info(f"Processing {len(package_prefixes)} packages")
    if force_reprocess:
        logger.info("Force mode enabled - will reprocess all audio files")
    
    total_processed = 0
    total_failed = 0
    total_skipped = 0
    all_reports = []
    all_unified_transcriptions = []
    
    for prefix in package_prefixes:
        logger.info(f"\nProcessing package: {prefix}")
        processor = AudioProcessor(prefix)
        audio_files, manifest, skipped = get_audio_files(prefix, force_reprocess)
        processor.skipped_count = skipped
        
        if not audio_files and skipped == 0:
            logger.info(f"No audio files to process in {prefix}")
            continue
        elif not audio_files and skipped > 0:
            logger.info(f"All {skipped} audio files already processed in {prefix}")
            total_skipped += skipped
            continue
        
        if USE_ASYNC and len(audio_files) > 5:
            # Use async for larger batches
            processed, failed = asyncio.run(processor.process_async_batches(audio_files))
        else:
            # Use thread pool for smaller batches
            processed, failed = processor.process_parallel(audio_files)
        
        total_processed += processed
        total_failed += failed
        total_skipped += processor.skipped_count
        
        # Save unified transcriptions
        if processed > 0 or processor.previously_processed > 0:
            unified_path, summary_path, text_path = processor.save_unified_transcriptions()
            all_unified_transcriptions.append({
                "package": prefix,
                "unified_transcriptions": unified_path,
                "summary_transcriptions": summary_path,
                "text_transcriptions": text_path,
                "new_processed": processed,
                "previously_processed": processor.previously_processed
            })
        
        # Save job report
        report_path = processor.save_job_report()
        all_reports.append(report_path)
        
        # Summary for this package
        elapsed = time.time() - processor.start_time
        logger.info(f"Package {prefix} complete: "
                   f"{processed} new processed, {processor.skipped_count} skipped, {failed} failed "
                   f"in {elapsed:.1f} seconds")
    
    logger.info(f"\nAll packages complete: "
               f"{total_processed} total processed, "
               f"{total_skipped} total skipped, "
               f"{total_failed} total failed")
    
    # Save master report
    master_report = {
        "job_type": "audio_processing_batch",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "packages_processed": len(package_prefixes),
        "total_processed": total_processed,
        "total_skipped": total_skipped,
        "total_failed": total_failed,
        "force_reprocess": force_reprocess,
        "individual_reports": all_reports,
        "unified_transcriptions": all_unified_transcriptions
    }
    
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_report_name = f"scorm-output/audio_processing_master_report_{timestamp}.json"
    
    master_client = container.get_blob_client(master_report_name)
    master_client.upload_blob(
        json.dumps(master_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Master report saved to: {master_report_name}")


def main():
    p = argparse.ArgumentParser(
        description="Optimized audio processor with Azure Speech and OpenAI"
    )
    p.add_argument(
        "-p", "--prefix",
        help="Single blob prefix (e.g. scorm-output/<packageId>)"
    )
    p.add_argument(
        "-a", "--all",
        action="store_true",
        help="Process all packages under scorm-output/"
    )
    p.add_argument(
        "-t", "--test",
        type=int,
        default=0,
        help="Test mode: process only first N audio files"
    )
    p.add_argument(
        "--batch",
        type=int,
        help="Process packages in batches of N"
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing of all audio files (ignore existing transcriptions)"
    )
    p.add_argument(
        "--test-connection",
        action="store_true",
        help="Test Azure Blob Storage connection"
    )
    
    args = p.parse_args()
    
    # Test connection if requested
    if args.test_connection:
        try:
            logger.info("Testing Azure Blob Storage connection...")
            logger.info(f"Container: {INPUT_CONTAINER}")
            
            # Test if container exists
            if container.exists():
                logger.info("✓ Container exists and is accessible")
                
                # Try to list some blobs
                blob_count = 0
                for blob in container.list_blobs():
                    blob_count += 1
                    if blob_count >= 5:
                        break
                
                logger.info(f"✓ Successfully listed {blob_count} blob(s)")
                logger.info("Connection test successful!")
            else:
                logger.error("✗ Container does not exist or is not accessible")
                
        except Exception as e:
            logger.error(f"✗ Connection test failed: {e}")
            logger.error("\nTroubleshooting steps:")
            logger.error("1. Check BLOB_CONN_STR in your .env file")
            logger.error("2. Ensure the connection string has proper permissions")
            logger.error("3. Verify INPUT_CONTAINER name is correct")
            logger.error("4. Check if your IP is allowed in Storage Account firewall")
        return
    
    if args.all:
        try:
            # Get all package prefixes
            packages = get_all_packages()
            logger.info(f"Found {len(packages)} packages to process")
            
            if args.batch:
                # Process in batches
                for i in range(0, len(packages), args.batch):
                    batch = packages[i:i + args.batch]
                    logger.info(f"Processing batch {i//args.batch + 1}: {len(batch)} packages")
                    process_multiple_packages(batch, args.force)
            else:
                # Process all at once
                process_multiple_packages(packages, args.force)
                
        except Exception as e:
            logger.error(f"Failed to process packages: {e}")
            return
    
    elif args.prefix:
        try:
            processor = AudioProcessor(args.prefix.rstrip("/"))
            audio_files, manifest, skipped = get_audio_files(args.prefix.rstrip("/"), args.force)
            processor.skipped_count = skipped
            
            if not audio_files and skipped == 0:
                logger.info("No audio files to process")
                return
            elif not audio_files and skipped > 0:
                logger.info(f"All {skipped} audio files already processed. Use --force to reprocess.")
                return
            
            # Apply test limit if specified
            if args.test > 0:
                audio_files = audio_files[:args.test]
                logger.info(f"Test mode: processing only {len(audio_files)} audio files")
            
            if USE_ASYNC and len(audio_files) > 5:
                processed, failed = asyncio.run(processor.process_async_batches(audio_files))
            else:
                processed, failed = processor.process_parallel(audio_files)
            
            # Save unified transcriptions
            unified_path = None
            summary_path = None
            text_path = None
            if processed > 0 or processor.previously_processed > 0:
                unified_path, summary_path, text_path = processor.save_unified_transcriptions()
            
            # Save job report
            report_path = processor.save_job_report()
            
            # Final summary
            elapsed = time.time() - processor.start_time
            logger.info(f"\nProcessing complete:")
            logger.info(f"  New processed: {processed}")
            logger.info(f"  Previously processed: {processor.previously_processed}")
            logger.info(f"  Skipped: {processor.skipped_count}")
            logger.info(f"  Failed: {failed}")
            logger.info(f"  Total time: {elapsed:.1f} seconds")
            logger.info(f"  Average: {elapsed/processed:.1f} seconds/audio" if processed > 0 else "")
            logger.info(f"  Job report saved to: {report_path}")
            if unified_path:
                logger.info(f"  Unified transcriptions: {unified_path}")
                logger.info(f"  Summary transcriptions: {summary_path}")
                logger.info(f"  Text transcriptions: {text_path}")
                
        except Exception as e:
            logger.error(f"Failed to process package: {e}")
            return
    
    else:
        try:
            # List available packages
            packages = get_all_packages()
            print(f"\nAvailable packages ({len(packages)}):")
            for pkg in packages[:10]:
                print(f"  - {pkg}")
            if len(packages) > 10:
                print(f"  ... and {len(packages) - 10} more")
            print("\nUse --prefix <package> to process a specific package")
            print("Use --all to process all packages")
            
            # Usage examples
            print("\nExamples:")
            print("  python azure_audio_extract.py --test-connection")
            print("  python azure_audio_extract.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS")
            print("  python azure_audio_extract.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --test 3")
            print("  python azure_audio_extract.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --force")
            print("  python azure_audio_extract.py --all")
            print("  python azure_audio_extract.py --all --batch 5")
            print("  python azure_audio_extract.py --all --force")
            
        except Exception as e:
            logger.error(f"Failed to list packages: {e}")
            logger.info("\nRun with --test-connection to diagnose connection issues")

if __name__ == "__main__":
    main()