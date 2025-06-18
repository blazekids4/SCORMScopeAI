import os
import tempfile
import zipfile
import json
import asyncio
import aiofiles
from typing import List, Dict, Tuple
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from functools import partial
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from dotenv import load_dotenv
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()

# Configuration
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
OUTPUT_PREFIX   = os.getenv("OUTPUT_PREFIX", "scorm-output")
MAX_WORKERS=8
BATCH_SIZE=20

# Azure Blob clients
credential   = DefaultAzureCredential()
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)


async def async_upload_batch(files_data: List[Tuple[str, bytes]]):
    """Upload multiple files asynchronously"""
    async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
        async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
        
        tasks = []
        for blob_name, data in files_data:
            task = async_container.upload_blob(name=blob_name, data=data, overwrite=True)
            tasks.append(task)
        
        await asyncio.gather(*tasks)


def download_and_extract_optimized(zip_blob_name: str, extract_to: str = None) -> Tuple[str, str]:
    """Download and extract with streaming to reduce memory usage"""
    package_id = os.path.splitext(os.path.basename(zip_blob_name))[0]
    tmpdir     = extract_to or tempfile.mkdtemp(prefix=f"{package_id}_")
    os.makedirs(tmpdir, exist_ok=True)

    # Stream download to reduce memory usage
    zip_path = os.path.join(tmpdir, os.path.basename(zip_blob_name))
    blob_client = container.get_blob_client(zip_blob_name)
    
    with open(zip_path, "wb") as f:
        stream = blob_client.download_blob()
        for chunk in stream.chunks():
            f.write(chunk)

    # Extract with better error handling
    extract_dir = os.path.join(tmpdir, "extracted")
    os.makedirs(extract_dir, exist_ok=True)
    
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(extract_dir)
    finally:
        # Clean up zip file to save space
        os.remove(zip_path)

    return package_id, extract_dir


def identify_file_types_optimized(extract_dir: str) -> List[Dict]:
    """Optimized file identification with os.scandir"""
    mapping = {
        "html": "text", "js": "text", "css": "text", "xml": "text",
        "json": "text", "txt": "text", "pdf": "pdf",
        "png": "image", "jpg": "image", "gif": "image",
        "mp3": "audio", "wav": "audio",
        "mp4": "video", "mov": "video"
    }
    
    files = []
    
    def scan_directory(path):
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    if entry.is_file():
                        rel = os.path.relpath(entry.path, extract_dir).replace("\\", "/")
                        ext = os.path.splitext(entry.name)[1].lower().lstrip(".")
                        files.append({
                            "path": rel,
                            "extension": ext,
                            "category": mapping.get(ext, "other"),
                            "size": entry.stat().st_size  # Add file size for optimization
                        })
                    elif entry.is_dir():
                        scan_directory(entry.path)
        except PermissionError:
            logger.warning(f"Permission denied: {path}")
    
    scan_directory(extract_dir)
    return files


async def upload_package_files_async(extract_dir: str, pkg_id: str, file_list: List[Dict]):
    """Upload files in batches asynchronously"""
    # Create manifest
    manifest_data = json.dumps({"packageId": pkg_id, "files": file_list}, indent=2).encode('utf-8')
    manifest_blob_name = f"{OUTPUT_PREFIX}/{pkg_id}/{pkg_id}_manifest.json"
    
    # Collect all files to upload
    upload_queue = [(manifest_blob_name, manifest_data)]
    
    for root, _, names in os.walk(extract_dir):
        for name in names:
            local_path = os.path.join(root, name)
            rel_path = os.path.relpath(local_path, extract_dir).replace("\\", "/")
            blob_name = f"{OUTPUT_PREFIX}/{pkg_id}/{rel_path}"
            
            # Read file data
            try:
                with open(local_path, "rb") as f:
                    data = f.read()
                upload_queue.append((blob_name, data))
            except Exception as e:
                logger.error(f"Error reading {local_path}: {e}")
    
    # Upload in batches
    for i in range(0, len(upload_queue), BATCH_SIZE):
        batch = upload_queue[i:i + BATCH_SIZE]
        await async_upload_batch(batch)
    
    logger.info(f"[Uploaded] {pkg_id} → {OUTPUT_PREFIX}/{pkg_id} ({len(upload_queue)} files)")


def process_single_package(zip_blob: str) -> str:
    """Process a single SCORM package"""
    try:
        pkg_id, extract_dir = download_and_extract_optimized(zip_blob)
        file_list = identify_file_types_optimized(extract_dir)
        
        # Run async upload
        asyncio.run(upload_package_files_async(extract_dir, pkg_id, file_list))
        
        # Cleanup
        import shutil
        shutil.rmtree(extract_dir, ignore_errors=True)
        
        return f"Success: {pkg_id}"
    except Exception as e:
        logger.error(f"Error processing {zip_blob}: {e}")
        return f"Failed: {zip_blob} - {str(e)}"


def prepare_packages_parallel():
    """Process multiple packages in parallel"""
    # Get all zip files
    blobs = container.list_blobs(name_starts_with="scorm-input/")
    zip_files = [b.name for b in blobs if b.name.lower().endswith(".zip")]
    
    if not zip_files:
        logger.info("No SCORM packages found to process")
        return
    
    logger.info(f"Found {len(zip_files)} SCORM packages to process")
    
    # Process in parallel using ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        results = list(executor.map(process_single_package, zip_files))
    
    # Report results
    for result in results:
        logger.info(result)


def prepare_packages_batch():
    """Alternative: Process packages in batches with shared resources"""
    blobs = container.list_blobs(name_starts_with="scorm-input/")
    zip_files = [b.name for b in blobs if b.name.lower().endswith(".zip")]
    
    # Process in batches to control memory usage
    for i in range(0, len(zip_files), MAX_WORKERS):
        batch = zip_files[i:i + MAX_WORKERS]
        logger.info(f"Processing batch {i//MAX_WORKERS + 1}: {len(batch)} packages")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            results = list(executor.map(process_single_package, batch))
            
        for result in results:
            logger.info(result)


if __name__ == "__main__":
    # Use parallel processing for better performance
    prepare_packages_parallel()
    
    # Alternative: Use batch processing if memory is a concern
    # prepare_packages_batch()