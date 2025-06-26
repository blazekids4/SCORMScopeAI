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
from datetime import datetime
from pathlib import Path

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

BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
MAX_WORKERS=8
BATCH_SIZE=20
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


def process_multiple_packages(package_prefixes: List[str], force_reprocess: bool = False):
    """Process multiple SCORM packages in parallel with master report"""
    start_time = time.time()
    logger.info(f"Processing {len(package_prefixes)} packages")
    if force_reprocess:
        logger.info("Force mode enabled - will reprocess all text files")
    
    total_processed = 0
    total_skipped = 0
    total_failed = 0
    all_reports = []
    all_text_indices = []
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = []
        
        for prefix in package_prefixes:
            future = executor.submit(process_single_package_with_report, prefix, force_reprocess)
            futures.append((future, prefix))
        
        completed = 0
        for future, prefix in futures:
            try:
                result = future.result()
                completed += 1
                logger.info(f"Completed {completed}/{len(package_prefixes)} packages")
                
                if result:
                    total_processed += result['processed']
                    total_skipped += result['skipped']
                    total_failed += result['failed']
                    
                    if result['report_path']:
                        all_reports.append(result['report_path'])
                    if result['text_index_path']:
                        all_text_indices.append({
                            "package": prefix,
                            "text_index": result['text_index_path'],
                            "files_processed": result['processed']
                        })
                        
            except Exception as e:
                logger.error(f"Failed to process {prefix}: {e}")
                total_failed += 1
    
    elapsed = time.time() - start_time
    
    # Save master report
    master_report = {
        "job_type": "text_processing_batch",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "packages_processed": len(package_prefixes),
        "total_processed": total_processed,
        "total_skipped": total_skipped,
        "total_failed": total_failed,
        "force_reprocess": force_reprocess,
        "total_time_seconds": elapsed,
        "packages_per_hour": len(package_prefixes) / (elapsed / 3600) if elapsed > 0 else 0,
        "individual_reports": all_reports,
        "text_indices": all_text_indices
    }
    
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_report_name = f"scorm-output/text_processing_master_report_{timestamp}.json"
    
    master_client = container.get_blob_client(master_report_name)
    master_client.upload_blob(
        json.dumps(master_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Total processing time: {elapsed:.1f} seconds")
    logger.info(f"Master report saved to: {master_report_name}")


def process_single_package_with_report(prefix: str, force_reprocess: bool = False) -> Dict:
    """Process a single package with job report"""
    start_time = time.time()
    prefix = prefix.rstrip("/")
    package_id = os.path.basename(prefix)
    
    # 1) Download manifest
    manifest_blob = f"{prefix}/{package_id}_manifest.json"
    logger.info(f"Processing package: {prefix}")
    
    try:
        manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
        manifest = json.loads(manifest_data)
    except ResourceNotFoundError:
        logger.error(f"Manifest not found: {manifest_blob}")
        return {
            'processed': 0,
            'skipped': 0,
            'failed': 1,
            'report_path': None,
            'text_index_path': None
        }
    
    # 2) Filter text files
    files = manifest.get("files", [])
    all_text_files = [f for f in files if f.get("category") == "text"]
    total = len(all_text_files)
    logger.info(f"Found {total} text files in {package_id}")
    
    if total == 0:
        logger.warning(f"No text files found in {package_id}")
        return {
            'processed': 0,
            'skipped': 0,
            'failed': 0,
            'report_path': None,
            'text_index_path': None
        }
    
    # Check if already processed
    text_blob_path = f"{prefix}/{package_id}_text.json"
    processed_count = 0
    skipped_count = 0
    
    if not force_reprocess and container.get_blob_client(text_blob_path).exists():
        logger.info(f"Text index already exists for {package_id}, skipping")
        skipped_count = total
        processed_count = 0
        text_index = {}
    else:
        # 3) Process files
        start_process_time = time.time()
        
        if USE_ASYNC and total > 50:  # Use async for larger packages
            logger.info(f"Using async processing for {package_id}")
            extractor = TextExtractor()
            text_index = asyncio.run(process_files_async(prefix, all_text_files, extractor))
        else:
            logger.info(f"Using parallel processing for {package_id}")
            text_index = process_files_parallel(prefix, all_text_files)
        
        process_time = time.time() - start_process_time
        processed_count = len(text_index)
        logger.info(f"Processed {processed_count} files in {process_time:.1f} seconds")
        
        # 4) Upload consolidated text index
        logger.info(f"Uploading text index: {text_blob_path}")
        
        container.get_blob_client(text_blob_path).upload_blob(
            json.dumps(text_index, indent=2, ensure_ascii=False),
            overwrite=True
        )
    
    # Create job report
    elapsed = time.time() - start_time
    job_report = {
        "package_id": package_id,
        "prefix": prefix,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "total_text_files": total,
        "processed": processed_count,
        "skipped": skipped_count,
        "failed": total - processed_count - skipped_count,
        "force_reprocess": force_reprocess,
        "processing_time_seconds": elapsed,
        "files_per_second": processed_count / elapsed if elapsed > 0 and processed_count > 0 else 0,
        "text_index_path": text_blob_path if processed_count > 0 or skipped_count > 0 else None
    }
    
    # Save job report
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    report_blob_name = f"{prefix}/{package_id}_text_processing_report_{timestamp}.json"
    
    report_client = container.get_blob_client(report_blob_name)
    report_client.upload_blob(
        json.dumps(job_report, indent=2),
        overwrite=True
    )
    
    # Also save a latest report for easy access
    latest_report_name = f"{prefix}/{package_id}_text_processing_report_latest.json"
    latest_client = container.get_blob_client(latest_report_name)
    latest_client.upload_blob(
        json.dumps(job_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Completed {package_id}")
    
    return {
        'processed': processed_count,
        'skipped': skipped_count,
        'failed': job_report['failed'],
        'report_path': report_blob_name,
        'text_index_path': text_blob_path if processed_count > 0 or skipped_count > 0 else None
    }


def process_single_package_optimized(prefix: str):
    """Process a single package (legacy method for backward compatibility)"""
    result = process_single_package_with_report(prefix, force_reprocess=False)
    return result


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
    p.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing of all text files (ignore existing extracts)"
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
        return
    
    if args.all:
        # Process all packages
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
    
    elif args.prefix:
        # Process single package
        result = process_single_package_with_report(args.prefix, args.force)
        
        # Print summary
        logger.info(f"\nProcessing complete:")
        logger.info(f"  Processed: {result['processed']}")
        logger.info(f"  Skipped: {result['skipped']}")
        logger.info(f"  Failed: {result['failed']}")
        if result['report_path']:
            logger.info(f"  Report: {result['report_path']}")
        if result['text_index_path']:
            logger.info(f"  Text index: {result['text_index_path']}")
    
    else:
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
        print("  python text_files_extractor.py --test-connection")
        print("  python text_files_extractor.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS")
        print("  python text_files_extractor.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --force")
        print("  python text_files_extractor.py --all")
        print("  python text_files_extractor.py --all --batch 5")
        print("  python text_files_extractor.py --all --force")


if __name__ == "__main__":
    main()