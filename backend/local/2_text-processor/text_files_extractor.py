import os
import json
import argparse
import asyncio
import aiofiles
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import multiprocessing
from functools import partial
import time
import logging

from dotenv import load_dotenv
from bs4 import BeautifulSoup
from azure.storage.blob import BlobServiceClient
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.core.exceptions import ResourceNotFoundError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# ──────────── Load .env & Azure best practice ─────────────────
load_dotenv()
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
MAX_WORKERS     = int(os.getenv("MAX_WORKERS", "8"))
BATCH_SIZE      = int(os.getenv("BATCH_SIZE", "20"))
USE_ASYNC       = os.getenv("USE_ASYNC", "true").lower() == "true"

if not BLOB_CONN_STR or not INPUT_CONTAINER:
    raise RuntimeError("Missing BLOB_CONN_STR or INPUT_CONTAINER in .env")

# Initialize clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)


class TextExtractor:
    """Optimized text extraction with caching and parallel processing"""
    
    def __init__(self):
        self.parser_cache = {}  # Cache BeautifulSoup parsers
        
    def extract_text_from_bytes(self, data: bytes, ext: str, file_path: str = "") -> str:
        """Extract text with optimizations"""
        try:
            if ext in ("html", "xml"):
                # Use lxml parser if available (faster)
                parser = "lxml" if "lxml" in self.parser_cache else "html.parser"
                soup = BeautifulSoup(data, parser)
                # More efficient text extraction
                texts = []
                for element in soup.stripped_strings:
                    texts.append(element)
                return " ".join(texts)
                
            if ext == "json":
                obj = json.loads(data)
                # Optimized flattening
                return self._flatten_json_optimized(obj)
                
            # For plain text files
            if ext in ("txt", "js", "css", "log"):
                # Detect encoding more efficiently
                try:
                    return data.decode("utf-8")
                except UnicodeDecodeError:
                    return data.decode("latin-1", errors="ignore")
                    
            return data.decode("utf-8", errors="ignore")
            
        except Exception as ex:
            logger.error(f"Error extracting {ext} from {file_path}: {ex}")
            return f"[error extracting {ext}: {ex}]"
    
    def _flatten_json_optimized(self, obj: Any, texts: List[str] = None) -> str:
        """Optimized JSON flattening using list accumulation"""
        if texts is None:
            texts = []
            
        if isinstance(obj, str):
            texts.append(obj)
        elif isinstance(obj, dict):
            for value in obj.values():
                self._flatten_json_optimized(value, texts)
        elif isinstance(obj, list):
            for item in obj:
                self._flatten_json_optimized(item, texts)
                
        return " ".join(texts) if texts else ""


async def download_blob_async(blob_path: str) -> bytes:
    """Asynchronously download a blob"""
    async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
        async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
        try:
            blob_client = async_container.get_blob_client(blob_path)
            stream = await blob_client.download_blob()
            return await stream.readall()
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_path}")
            return b""


async def process_files_async(prefix: str, text_files: List[Dict], extractor: TextExtractor) -> Dict[str, str]:
    """Process files asynchronously for better I/O performance"""
    text_index = {}
    
    # Create tasks for all downloads
    tasks = []
    for entry in text_files:
        rel_path = entry["path"]
        blob_path = f"{prefix}/{rel_path}"
        ext = entry["extension"].lower()
        
        task = asyncio.create_task(download_blob_async(blob_path))
        tasks.append((task, rel_path, ext))
    
    # Process results as they complete
    total = len(tasks)
    completed = 0
    
    for task, rel_path, ext in tasks:
        try:
            data = await task
            if data:
                text = extractor.extract_text_from_bytes(data, ext, rel_path)
                text_index[rel_path] = text
                completed += 1
                if completed % 10 == 0 or completed == total:
                    logger.info(f"Processed {completed}/{total} files")
        except Exception as e:
            logger.error(f"Error processing {rel_path}: {e}")
            
    return text_index


def process_file_batch(batch_info: Tuple[str, List[Dict], TextExtractor]) -> Dict[str, str]:
    """Process a batch of files in a worker process"""
    prefix, file_batch, extractor = batch_info
    text_index = {}
    
    for entry in file_batch:
        rel_path = entry["path"]
        blob_path = f"{prefix}/{rel_path}"
        ext = entry["extension"].lower()
        
        try:
            blob_client = container.get_blob_client(blob_path)
            data = blob_client.download_blob().readall()
            text = extractor.extract_text_from_bytes(data, ext, rel_path)
            text_index[rel_path] = text
        except Exception as e:
            logger.error(f"Error processing {rel_path}: {e}")
            
    return text_index


def process_files_parallel(prefix: str, text_files: List[Dict]) -> Dict[str, str]:
    """Process files in parallel using ThreadPoolExecutor"""
    text_index = {}
    extractor = TextExtractor()
    total = len(text_files)
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # Submit all tasks
        futures = {}
        for idx, entry in enumerate(text_files):
            rel_path = entry["path"]
            blob_path = f"{prefix}/{rel_path}"
            ext = entry["extension"].lower()
            
            future = executor.submit(
                lambda bp, e, rp: (
                    rp,
                    extractor.extract_text_from_bytes(
                        container.get_blob_client(bp).download_blob().readall(),
                        e,
                        rp
                    )
                ),
                blob_path, ext, rel_path
            )
            futures[future] = rel_path
        
        # Process completed tasks
        completed = 0
        for future in as_completed(futures):
            try:
                rel_path, text = future.result()
                text_index[rel_path] = text
                completed += 1
                if completed % 10 == 0 or completed == total:
                    logger.info(f"Processed {completed}/{total} files")
            except Exception as e:
                logger.error(f"Error: {e}")
                
    return text_index


def process_multiple_packages(package_prefixes: List[str]):
    """Process multiple SCORM packages in parallel"""
    start_time = time.time()
    logger.info(f"Processing {len(package_prefixes)} packages")
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = []
        
        for prefix in package_prefixes:
            future = executor.submit(process_single_package_optimized, prefix)
            futures.append((future, prefix))
        
        completed = 0
        for future, prefix in futures:
            try:
                future.result()
                completed += 1
                logger.info(f"Completed {completed}/{len(package_prefixes)} packages")
            except Exception as e:
                logger.error(f"Failed to process {prefix}: {e}")
    
    elapsed = time.time() - start_time
    logger.info(f"Total processing time: {elapsed:.1f} seconds")


def process_single_package_optimized(prefix: str):
    """Process a single package with optimizations"""
    prefix = prefix.rstrip("/")
    package_id = os.path.basename(prefix)
    
    # 1) Download manifest
    manifest_blob = f"{prefix}/{package_id}_manifest.json"
    logger.info(f"Downloading manifest: {manifest_blob}")
    
    try:
        manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
        manifest = json.loads(manifest_data)
    except ResourceNotFoundError:
        logger.error(f"Manifest not found: {manifest_blob}")
        return
    
    # 2) Filter text files
    files = manifest.get("files", [])
    text_files = [f for f in files if f.get("category") == "text"]
    total = len(text_files)
    logger.info(f"Found {total} text files in {package_id}")
    
    if total == 0:
        logger.warning(f"No text files found in {package_id}")
        return
    
    # 3) Process files based on configuration
    start_time = time.time()
    
    if USE_ASYNC and total > 50:  # Use async for larger packages
        logger.info(f"Using async processing for {package_id}")
        extractor = TextExtractor()
        text_index = asyncio.run(process_files_async(prefix, text_files, extractor))
    else:
        logger.info(f"Using parallel processing for {package_id}")
        text_index = process_files_parallel(prefix, text_files)
    
    process_time = time.time() - start_time
    logger.info(f"Processed {len(text_index)} files in {process_time:.1f} seconds")
    
    # 4) Upload consolidated text index
    text_blob_path = f"{prefix}/{package_id}_text.json"
    logger.info(f"Uploading text index: {text_blob_path}")
    
    container.get_blob_client(text_blob_path).upload_blob(
        json.dumps(text_index, indent=2, ensure_ascii=False),
        overwrite=True
    )
    
    logger.info(f"Completed {package_id}")


def get_all_packages() -> List[str]:
    """Get all SCORM packages from blob storage"""
    packages = set()
    
    # List all blobs with scorm-output prefix
    blobs = container.list_blobs(name_starts_with="scorm-output/")
    
    for blob in blobs:
        if "_manifest.json" in blob.name:
            # Extract package prefix from manifest path
            prefix = blob.name.rsplit("/", 1)[0]
            packages.add(prefix)
    
    return sorted(list(packages))


def main():
    p = argparse.ArgumentParser(
        description="Extract text from SCORM blobs for LLM indexing (optimized)"
    )
    p.add_argument(
        "-p", "--prefix",
        help="scorm-output/<packageId> folder (if not specified, processes all)"
    )
    p.add_argument(
        "--all", 
        action="store_true",
        help="Process all SCORM packages in parallel"
    )
    p.add_argument(
        "--batch",
        type=int,
        help="Process packages in batches of N"
    )
    
    args = p.parse_args()
    
    if args.all:
        # Process all packages
        packages = get_all_packages()
        logger.info(f"Found {len(packages)} packages to process")
        
        if args.batch:
            # Process in batches
            for i in range(0, len(packages), args.batch):
                batch = packages[i:i + args.batch]
                logger.info(f"Processing batch {i//args.batch + 1}: {len(batch)} packages")
                process_multiple_packages(batch)
        else:
            # Process all at once
            process_multiple_packages(packages)
    
    elif args.prefix:
        # Process single package
        process_single_package_optimized(args.prefix)
    
    else:
        # List available packages
        packages = get_all_packages()
        print(f"\nAvailable packages ({len(packages)}):")
        for pkg in packages:
            print(f"  - {pkg}")
        print("\nUse --prefix <package> to process a specific package")
        print("Use --all to process all packages")


if __name__ == "__main__":
    main()