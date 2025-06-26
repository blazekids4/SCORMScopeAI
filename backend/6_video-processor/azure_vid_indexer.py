import os
import re
import json
import argparse
import asyncio
import time
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import logging
from pathlib import Path

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from VideoIndexerClient.VidClient import VideoIndexerClient

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Reduce Azure SDK logging noise
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)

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

# Performance tuning parameters
MAX_WORKERS = 3  # Lower for video processing due to API limits
BATCH_SIZE = 3
USE_ASYNC = os.getenv("USE_ASYNC", "true").lower() == "true"
MAX_RETRIES = 3
RETRY_DELAY = 5
POLL_INTERVAL = 30  # Seconds between status checks
INDEXING_TIMEOUT = 3600  # 1 hour timeout for video indexing

# Debug logging for environment variables
logger.debug(f"BLOB_CONN_STR present: {bool(BLOB_CONN_STR)}")
logger.debug(f"INPUT_CONTAINER: {INPUT_CONTAINER}")

if not all([BLOB_CONN_STR, INPUT_CONTAINER]):
    missing = []
    if not BLOB_CONN_STR: missing.append("BLOB_CONN_STR")
    if not INPUT_CONTAINER: missing.append("INPUT_CONTAINER")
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

# Video Indexer client factory for thread safety
def create_video_indexer_client():
    """Create a new Video Indexer client instance"""
    return VideoIndexerClient()


class VideoProcessor:
    """Optimized video processor with batching and parallel processing"""
    
    def __init__(self, prefix: str):
        self.prefix = prefix.rstrip("/")
        self.package_id = os.path.basename(self.prefix)
        self.processed_count = 0
        self.failed_count = 0
        self.skipped_count = 0
        self.start_time = time.time()
        self.all_insights = {}  # Collect all video insights for unified output
        self.previously_processed = 0
        
        # Load existing insights if available
        self._load_existing_insights()
        
        self.job_report = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "start_time": datetime.utcnow().isoformat() + "Z",
            "previously_processed": self.previously_processed,
            "skipped": self.skipped_count,
            "processed_videos": [],
            "failed_videos": [],
            "statistics": {}
        }
    
    def _load_existing_insights(self):
        """Load previously processed video insights"""
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_video_insights.json"
        try:
            unified_client = container.get_blob_client(unified_blob_name)
            unified_data = json.loads(unified_client.download_blob().readall())
            self.all_insights = unified_data.get("videos", {})
            self.previously_processed = len(self.all_insights)
            logger.info(f"Loaded {self.previously_processed} existing video insights")
        except ResourceNotFoundError:
            logger.info("No existing video insights found")
        
    def log_progress(self, total: int, message: str = ""):
        """Log processing progress"""
        elapsed = time.time() - self.start_time
        rate = self.processed_count / elapsed if elapsed > 0 else 0
        remaining = total - self.processed_count - self.skipped_count
        eta = remaining / rate if rate > 0 else 0
        
        logger.info(f"Progress: {self.processed_count + self.skipped_count}/{total} "
                   f"(New: {self.processed_count}, Skipped: {self.skipped_count}, Failed: {self.failed_count}) "
                   f"Rate: {rate:.2f} videos/hour "
                   f"ETA: {eta/60:.0f} minutes {message}")
    
    def get_blob_sas_url(self, blob_name: str) -> str:
        """Generate SAS URL for blob"""
        sas_token = generate_blob_sas(
            account_name=blob_service.account_name,
            container_name=container.container_name,
            blob_name=blob_name,
            account_key=blob_service.credential.account_key,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.utcnow() + timedelta(hours=4)  # Longer expiry for video processing
        )
        return f"https://{blob_service.account_name}.blob.core.windows.net/{container.container_name}/{blob_name}?{sas_token}"
    
    def wait_for_video_indexing(self, video_id: str, video_indexer_client: VideoIndexerClient) -> Dict:
        """Poll Azure Video Indexer until video is processed"""
        start_time = time.time()
        last_state = None
        
        while True:
            try:
                insights = video_indexer_client.get_video_index(video_id)
                state = insights.get("state", "Unknown")
                
                if state != last_state:
                    logger.info(f"Video {video_id} state: {state}")
                    last_state = state
                
                if state == "Processed":
                    return insights
                elif state == "Failed":
                    raise Exception(f"Video indexing failed: {insights.get('message', 'Unknown error')}")
                
                elapsed = time.time() - start_time
                if elapsed > INDEXING_TIMEOUT:
                    raise TimeoutError(f"Video indexing timed out after {INDEXING_TIMEOUT} seconds")
                
                time.sleep(POLL_INTERVAL)
                
            except Exception as e:
                if "timeout" in str(e).lower():
                    raise
                logger.warning(f"Error checking video status: {e}, retrying...")
                time.sleep(POLL_INTERVAL)
    
    async def process_video_async(self, video_entry: Dict) -> Tuple[str, bool, Dict]:
        """Process a single video asynchronously"""
        rel_path = video_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        video_id = None
        
        for attempt in range(MAX_RETRIES):
            try:
                # Generate SAS URL
                video_url = self.get_blob_sas_url(blob_path)
                video_name = os.path.basename(rel_path)
                
                # Create video indexer client for this operation
                video_indexer_client = create_video_indexer_client()
                
                # Upload video (this is synchronous in the VideoIndexerClient)
                logger.info(f"Uploading video: {video_name}")
                upload_response = await asyncio.get_event_loop().run_in_executor(
                    None, 
                    video_indexer_client.upload_video_url,
                    video_name,
                    video_url
                )
                
                video_id = upload_response.get("id")
                if not video_id:
                    raise Exception("Failed to get video ID from upload response")
                
                logger.info(f"Video uploaded, ID: {video_id}")
                
                # Wait for processing (run in executor to not block)
                insights = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self.wait_for_video_indexing,
                    video_id,
                    video_indexer_client
                )
                
                # Extract key insights
                processed_insights = self.extract_key_insights(insights)
                
                # Store the insights
                self.all_insights[rel_path] = {
                    "path": rel_path,
                    "video_id": video_id,
                    "insights": processed_insights,
                    "full_insights": insights,
                    "size": video_entry.get("size", 0),
                    "processed_at": datetime.utcnow().isoformat() + "Z"
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_videos"].append({
                    "path": rel_path,
                    "video_id": video_id,
                    "process_time": process_time,
                    "duration": insights.get("durationInSeconds", 0)
                })
                
                return rel_path, True, {"video_id": video_id, "process_time": process_time}
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    await asyncio.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_videos"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time,
                        "video_id": video_id
                    })
                    
                    return rel_path, False, {"error": str(e)}
    
    def process_video_sync(self, video_entry: Dict, video_indexer_client: VideoIndexerClient) -> Tuple[str, bool, Dict]:
        """Process a single video synchronously with retry logic"""
        rel_path = video_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        video_id = None
        
        for attempt in range(MAX_RETRIES):
            try:
                # Generate SAS URL
                video_url = self.get_blob_sas_url(blob_path)
                video_name = os.path.basename(rel_path)
                
                # Upload video
                logger.info(f"Uploading video: {video_name}")
                upload_response = video_indexer_client.upload_video_url(video_name, video_url)
                
                video_id = upload_response.get("id")
                if not video_id:
                    raise Exception("Failed to get video ID from upload response")
                
                logger.info(f"Video uploaded, ID: {video_id}")
                
                # Wait for processing
                insights = self.wait_for_video_indexing(video_id, video_indexer_client)
                
                # Extract key insights
                processed_insights = self.extract_key_insights(insights)
                
                # Store the insights
                self.all_insights[rel_path] = {
                    "path": rel_path,
                    "video_id": video_id,
                    "insights": processed_insights,
                    "full_insights": insights,
                    "size": video_entry.get("size", 0),
                    "processed_at": datetime.utcnow().isoformat() + "Z"
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_videos"].append({
                    "path": rel_path,
                    "video_id": video_id,
                    "process_time": process_time,
                    "duration": insights.get("durationInSeconds", 0)
                })
                
                return rel_path, True, {"video_id": video_id, "process_time": process_time}
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_videos"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time,
                        "video_id": video_id
                    })
                    
                    return rel_path, False, {"error": str(e)}
    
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
        
        # Extract transcript
        if insights.get("videos") and insights["videos"][0].get("insights"):
            video_insights = insights["videos"][0]["insights"]
            
            # Transcript
            if video_insights.get("transcript"):
                transcript_lines = []
                for item in video_insights["transcript"]:
                    if item.get("text"):
                        transcript_lines.append(item["text"])
                key_insights["transcript"] = " ".join(transcript_lines)
            
            # Keywords
            if video_insights.get("keywords"):
                key_insights["keywords"] = [
                    {"name": kw.get("name"), "confidence": kw.get("confidence", 0)}
                    for kw in video_insights["keywords"][:10]  # Top 10
                ]
            
            # Topics
            if video_insights.get("topics"):
                key_insights["topics"] = [
                    {"name": topic.get("name"), "confidence": topic.get("confidence", 0)}
                    for topic in video_insights["topics"][:10]
                ]
            
            # Labels
            if video_insights.get("labels"):
                key_insights["labels"] = [
                    {"name": label.get("name")}
                    for label in video_insights["labels"][:20]
                ]
            
            # OCR text
            if video_insights.get("ocr"):
                ocr_texts = []
                for ocr_item in video_insights["ocr"]:
                    if ocr_item.get("text"):
                        ocr_texts.append(ocr_item["text"])
                key_insights["ocr"] = ocr_texts[:20]  # First 20 OCR texts
            
            # Scenes
            if video_insights.get("scenes"):
                key_insights["scenes"] = [
                    {
                        "start": scene.get("instances", [{}])[0].get("start", "0"),
                        "end": scene.get("instances", [{}])[0].get("end", "0")
                    }
                    for scene in video_insights["scenes"][:10]
                ]
        
        return key_insights
    
    async def process_batch_async(self, video_batch: List[Dict], total: int):
        """Process a batch of videos asynchronously"""
        tasks = []
        
        for video_entry in video_batch:
            task = self.process_video_async(video_entry)
            tasks.append(task)
        
        # Process all tasks in the batch
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log progress
        self.log_progress(total)
        
        return results
    
    def process_parallel(self, video_files: List[Dict]):
        """Process videos in parallel using ThreadPoolExecutor"""
        total = len(video_files)
        logger.info(f"Processing {total} videos using {MAX_WORKERS} workers")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Create a video indexer client for each worker
            video_indexer_client = create_video_indexer_client()
            
            # Submit all tasks
            future_to_video = {
                executor.submit(self.process_video_sync, video_entry, video_indexer_client): video_entry
                for video_entry in video_files
            }
            
            # Process completed tasks
            for future in as_completed(future_to_video):
                try:
                    rel_path, success, details = future.result()
                    if success:
                        logger.debug(f"Completed: {rel_path}")
                    
                    # Log progress
                    self.log_progress(total)
                        
                except Exception as e:
                    logger.error(f"Task failed: {str(e)}")
        
        return self.processed_count, self.failed_count
    
    async def process_async_batches(self, video_files: List[Dict]):
        """Process videos in batches asynchronously"""
        total = len(video_files)
        logger.info(f"Processing {total} videos asynchronously in batches of {BATCH_SIZE}")
        
        # Process in batches
        for i in range(0, total, BATCH_SIZE):
            batch = video_files[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
            
            logger.info(f"Processing batch {batch_num}/{total_batches}")
            await self.process_batch_async(batch, total)
        
        return self.processed_count, self.failed_count
    
    def save_unified_insights(self):
        """Save all video insights to a single unified JSON file"""
        # Create unified insights file (includes both old and new)
        unified_data = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_videos": len(self.all_insights),
            "new_this_run": self.processed_count,
            "previously_processed": self.previously_processed,
            "videos": self.all_insights
        }
        
        # Save unified insights
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_video_insights.json"
        logger.info(f"Saving unified insights to: {unified_blob_name}")
        logger.info(f"  Total videos: {len(self.all_insights)}")
        logger.info(f"  New this run: {self.processed_count}")
        logger.info(f"  Previously processed: {self.previously_processed}")
        
        unified_client = container.get_blob_client(unified_blob_name)
        unified_client.upload_blob(
            json.dumps(unified_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        # Create a summary version with key insights only
        summary_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_videos": len(self.all_insights),
            "new_this_run": self.processed_count,
            "videos": {}
        }
        
        for path, data in self.all_insights.items():
            summary_data["videos"][path] = {
                "video_id": data["video_id"],
                "duration": data["insights"]["duration"],
                "language": data["insights"]["language"],
                "transcript": data["insights"]["transcript"],
                "keywords": data["insights"]["keywords"][:5],  # Top 5
                "topics": data["insights"]["topics"][:5],
                "labels": data["insights"]["labels"][:10]
            }
        
        summary_blob_name = f"{self.prefix}/{self.package_id}_video_insights_summary.json"
        summary_client = container.get_blob_client(summary_blob_name)
        summary_client.upload_blob(
            json.dumps(summary_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        logger.info(f"Saved summary insights to: {summary_blob_name}")
        
        # Create transcript-only file for easy consumption
        transcript_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "transcripts": {}
        }
        
        for path, data in self.all_insights.items():
            if data["insights"]["transcript"]:
                transcript_data["transcripts"][path] = data["insights"]["transcript"]
        
        transcript_blob_name = f"{self.prefix}/{self.package_id}_video_transcripts.json"
        transcript_client = container.get_blob_client(transcript_blob_name)
        transcript_client.upload_blob(
            json.dumps(transcript_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        return unified_blob_name, summary_blob_name, transcript_blob_name

    def save_job_report(self):
        """Save job report to blob storage"""
        # Calculate statistics
        elapsed = time.time() - self.start_time
        
        self.job_report["end_time"] = datetime.utcnow().isoformat() + "Z"
        self.job_report["statistics"] = {
            "total_videos": self.processed_count + self.failed_count + self.skipped_count,
            "processed": self.processed_count,
            "skipped": self.skipped_count,
            "failed": self.failed_count,
            "success_rate": (self.processed_count / (self.processed_count + self.failed_count) * 100) 
                            if (self.processed_count + self.failed_count) > 0 else 0,
            "total_time_seconds": elapsed,
            "total_time_hours": elapsed / 3600,
            "average_time_per_video": elapsed / self.processed_count if self.processed_count > 0 else 0,
            "processing_rate": self.processed_count / (elapsed / 3600) if elapsed > 0 else 0  # videos per hour
        }
        
        # Save report
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        report_blob_name = f"{self.prefix}/{self.package_id}_video_processing_report_{timestamp}.json"
        
        logger.info(f"Saving job report to: {report_blob_name}")
        
        report_client = container.get_blob_client(report_blob_name)
        report_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        # Also save a latest report for easy access
        latest_report_name = f"{self.prefix}/{self.package_id}_video_processing_report_latest.json"
        latest_client = container.get_blob_client(latest_report_name)
        latest_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        return report_blob_name


def get_video_files(prefix: str, force_reprocess: bool = False) -> Tuple[List[Dict], Dict, int]:
    """Get video files from manifest, filtering out already processed ones"""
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
    
    # Filter video files
    files = manifest.get("files", [])
    video_extensions = ['.mp4', '.mov', '.avi', '.mkv', '.wmv', '.flv', '.webm']
    all_video_files = [
        f for f in files 
        if (os.path.splitext(f.get("path", "").lower())[1] in video_extensions 
            or f.get("category", "") == "video")
    ]
    
    if force_reprocess:
        logger.info(f"Force mode: Will reprocess all {len(all_video_files)} video files")
        return all_video_files, manifest, 0
    
    # Check for existing processed videos
    package_id = os.path.basename(prefix)
    processed_videos = set()
    
    # Check if unified insights file exists
    unified_blob_name = f"{prefix}/{package_id}_all_video_insights.json"
    try:
        unified_client = container.get_blob_client(unified_blob_name)
        unified_data = json.loads(unified_client.download_blob().readall())
        processed_videos = set(unified_data.get("videos", {}).keys())
        logger.info(f"Found {len(processed_videos)} previously processed video files")
    except ResourceNotFoundError:
        logger.info("No previous processing found, will process all video files")
    
    # Filter out already processed videos
    video_files = [
        f for f in all_video_files 
        if f.get("path") not in processed_videos
    ]
    
    skipped_count = len(all_video_files) - len(video_files)
    if skipped_count > 0:
        logger.info(f"Skipping {skipped_count} already processed video files")
    
    logger.info(f"Found {len(video_files)} new video files to process")
    return video_files, manifest, skipped_count


def process_multiple_packages(package_prefixes: List[str], force_reprocess: bool = False):
    """Process multiple SCORM packages"""
    logger.info(f"Processing {len(package_prefixes)} packages")
    if force_reprocess:
        logger.info("Force mode enabled - will reprocess all video files")
    
    total_processed = 0
    total_failed = 0
    total_skipped = 0
    all_reports = []
    all_unified_insights = []
    
    for prefix in package_prefixes:
        logger.info(f"\nProcessing package: {prefix}")
        processor = VideoProcessor(prefix)
        video_files, manifest, skipped = get_video_files(prefix, force_reprocess)
        processor.skipped_count = skipped
        
        if not video_files and skipped == 0:
            logger.info(f"No video files to process in {prefix}")
            continue
        elif not video_files and skipped > 0:
            logger.info(f"All {skipped} video files already processed in {prefix}")
            total_skipped += skipped
            continue
        
        if USE_ASYNC and len(video_files) > 2:
            # Use async for larger batches
            processed, failed = asyncio.run(processor.process_async_batches(video_files))
        else:
            # Use thread pool for smaller batches
            processed, failed = processor.process_parallel(video_files)
        
        total_processed += processed
        total_failed += failed
        total_skipped += processor.skipped_count
        
        # Save unified insights
        if processed > 0 or processor.previously_processed > 0:
            unified_path, summary_path, transcript_path = processor.save_unified_insights()
            all_unified_insights.append({
                "package": prefix,
                "unified_insights": unified_path,
                "summary_insights": summary_path,
                "transcripts": transcript_path,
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
                   f"in {elapsed/60:.1f} minutes")
    
    logger.info(f"\nAll packages complete: "
               f"{total_processed} total processed, "
               f"{total_skipped} total skipped, "
               f"{total_failed} total failed")
    
    # Save master report
    master_report = {
        "job_type": "video_processing_batch",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "packages_processed": len(package_prefixes),
        "total_processed": total_processed,
        "total_skipped": total_skipped,
        "total_failed": total_failed,
        "force_reprocess": force_reprocess,
        "individual_reports": all_reports,
        "unified_insights": all_unified_insights
    }
    
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_report_name = f"scorm-output/video_processing_master_report_{timestamp}.json"
    
    master_client = container.get_blob_client(master_report_name)
    master_client.upload_blob(
        json.dumps(master_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Master report saved to: {master_report_name}")


def get_all_packages():
    """
    Retrieve all package prefixes from the container by listing unique folder names starting with 'scorm-output/'.
    """
    package_prefixes = []
    for blob in container.list_blobs(name_starts_with="scorm-output/"):
        prefix = '/'.join(blob.name.split('/')[:2])
        if prefix not in package_prefixes:
            package_prefixes.append(prefix)
    return package_prefixes

def main():
    p = argparse.ArgumentParser(
        description="Optimized video processor with Azure Video Indexer"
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
        help="Test mode: process only first N video files"
    )
    p.add_argument(
        "--batch",
        type=int,
        help="Process packages in batches of N"
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing of all video files (ignore existing insights)"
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
                
                # Test Video Indexer connection
                logger.info("\nTesting Video Indexer connection...")
                try:
                    vi_client = create_video_indexer_client()
                    logger.info("✓ Video Indexer client created successfully")
                except Exception as e:
                    logger.error(f"✗ Video Indexer connection failed: {e}")
                
                logger.info("\nConnection test successful!")
            else:
                logger.error("✗ Container does not exist or is not accessible")
                
        except Exception as e:
            logger.error(f"✗ Connection test failed: {e}")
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
            processor = VideoProcessor(args.prefix.rstrip("/"))
            video_files, manifest, skipped = get_video_files(args.prefix.rstrip("/"), args.force)
            processor.skipped_count = skipped
            
            if not video_files and skipped == 0:
                logger.info("No video files to process")
                return
            elif not video_files and skipped > 0:
                logger.info(f"All {skipped} video files already processed. Use --force to reprocess.")
                return
            
            # Apply test limit if specified
            if args.test > 0:
                video_files = video_files[:args.test]
                logger.info(f"Test mode: processing only {len(video_files)} video files")
            
            if USE_ASYNC and len(video_files) > 2:
                processed, failed = asyncio.run(processor.process_async_batches(video_files))
            else:
                processed, failed = processor.process_parallel(video_files)
            
            # Save unified insights
            unified_path = None
            summary_path = None
            transcript_path = None
            if processed > 0 or processor.previously_processed > 0:
                unified_path, summary_path, transcript_path = processor.save_unified_insights()
            
            # Save job report
            report_path = processor.save_job_report()
            
            # Final summary
            elapsed = time.time() - processor.start_time
            logger.info(f"\nProcessing complete:")
            logger.info(f"  New processed: {processed}")
            logger.info(f"  Previously processed: {processor.previously_processed}")
            logger.info(f"  Skipped: {processor.skipped_count}")
            logger.info(f"  Failed: {failed}")
            logger.info(f"  Total time: {elapsed/60:.1f} minutes")
            logger.info(f"  Average: {elapsed/processed/60:.1f} minutes/video" if processed > 0 else "")
            logger.info(f"  Job report saved to: {report_path}")
            if unified_path:
                logger.info(f"  Unified insights: {unified_path}")
                logger.info(f"  Summary insights: {summary_path}")
                logger.info(f"  Transcripts: {transcript_path}")
                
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
            print("  python azure_vid_indexer.py --test-connection")
            print("  python azure_vid_indexer.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS")
            print("  python azure_vid_indexer.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --test 1")
            print("  python azure_vid_indexer.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --force")
            print("  python azure_vid_indexer.py --all")
            print("  python azure_vid_indexer.py --all --batch 5")
            print("  python azure_vid_indexer.py --all --force")
            
        except Exception as e:
            logger.error(f"Failed to list packages: {e}")
            logger.info("\nRun with --test-connection to diagnose connection issues")


if __name__ == "__main__":
    main()