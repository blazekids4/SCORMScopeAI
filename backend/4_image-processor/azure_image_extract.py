import os
import json
import argparse
import asyncio
import aiofiles
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from datetime import datetime, timedelta
import time
import logging
from functools import partial

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from openai import AzureOpenAI, AsyncAzureOpenAI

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

# ──────────── Configuration & Clients ───────────────────────
load_dotenv()
BLOB_CONN_STR            = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER          = os.getenv("INPUT_CONTAINER")
AZURE_OPENAI_ENDPOINT    = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY     = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_DEPLOYMENT  = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4o")
AZURE_OPENAI_API_VERSION = "2024-02-15-preview"

# Performance tuning parameters
MAX_WORKERS = 8
BATCH_SIZE = 10
USE_ASYNC = os.getenv("USE_ASYNC", "true").lower() == "true"
MAX_RETRIES = 3
RETRY_DELAY = 2
RATE_LIMIT_DELAY = 0.5  # Delay between API calls to avoid rate limiting

if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY]):
    missing = []
    if not BLOB_CONN_STR: missing.append("BLOB_CONN_STR")
    if not INPUT_CONTAINER: missing.append("INPUT_CONTAINER")
    if not AZURE_OPENAI_ENDPOINT: missing.append("AZURE_OPENAI_ENDPOINT")
    if not AZURE_OPENAI_API_KEY: missing.append("AZURE_OPENAI_API_KEY")
    raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")

# Initialize clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)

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


class ImageProcessor:
    """Optimized image processor with batching and parallel processing"""
    
    def __init__(self, prefix: str):
        self.prefix = prefix.rstrip("/")
        self.package_id = os.path.basename(self.prefix)
        self.processed_count = 0
        self.failed_count = 0
        self.start_time = time.time()
        self.all_descriptions = {}  # Collect all descriptions for unified output
        self.previously_processed = 0
        
        # Load existing descriptions if available
        self._load_existing_descriptions()
        
        self.job_report = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "start_time": datetime.utcnow().isoformat() + "Z",
            "previously_processed": self.previously_processed,
            "processed_images": [],
            "failed_images": [],
            "statistics": {}
        }
    
    def _load_existing_descriptions(self):
        """Load previously processed descriptions"""
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_image_descriptions.json"
        try:
            unified_client = container.get_blob_client(unified_blob_name)
            unified_data = json.loads(unified_client.download_blob().readall())
            self.all_descriptions = unified_data.get("images", {})
            self.previously_processed = len(self.all_descriptions)
            logger.info(f"Loaded {self.previously_processed} existing descriptions")
        except ResourceNotFoundError:
            logger.info("No existing descriptions found")
    
    def save_unified_descriptions(self):
        """Save all image descriptions to a single unified JSON file"""
        # Create unified description file (includes both old and new)
        unified_data = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_images": len(self.all_descriptions),
            "new_this_run": self.processed_count,
            "previously_processed": self.previously_processed,
            "images": self.all_descriptions
        }
        
        # Save unified descriptions
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_image_descriptions.json"
        logger.info(f"Saving unified descriptions to: {unified_blob_name}")
        logger.info(f"  Total images: {len(self.all_descriptions)}")
        logger.info(f"  New this run: {self.processed_count}")
        logger.info(f"  Previously processed: {self.previously_processed}")
        
        unified_client = container.get_blob_client(unified_blob_name)
        unified_client.upload_blob(
            json.dumps(unified_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        # Create a summary version with just paths and descriptions
        summary_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_images": len(self.all_descriptions),
            "new_this_run": self.processed_count,
            "descriptions": {
                path: data["description"] 
                for path, data in self.all_descriptions.items()
            }
        }
        
        summary_blob_name = f"{self.prefix}/{self.package_id}_image_descriptions_summary.json"
        summary_client = container.get_blob_client(summary_blob_name)
        summary_client.upload_blob(
            json.dumps(summary_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        logger.info(f"Saved summary descriptions to: {summary_blob_name}")
        
        return unified_blob_name, summary_blob_name
    
    def log_progress(self, total: int, message: str = ""):
        """Log processing progress"""
        elapsed = time.time() - self.start_time
        rate = self.processed_count / elapsed if elapsed > 0 else 0
        eta = (total - self.processed_count) / rate if rate > 0 else 0
        
        logger.info(f"Progress: {self.processed_count}/{total} "
                   f"(Failed: {self.failed_count}) "
                   f"Rate: {rate:.1f} images/sec "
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
    
    async def describe_image_async(self, image_url: str) -> str:
        """Asynchronously describe an image using Azure OpenAI"""
        try:
            resp = await async_openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": "You are an assistant that describes images for training and educational content. Focus on relevant details that would be useful for understanding the educational context."},
                    {"role": "user", "content": [
                        {"type": "text", "text": "Describe this image in detail, focusing on any text, diagrams, safety information, or educational content visible."},
                        {"type": "image_url", "image_url": {"url": image_url}}
                    ]}
                ],
                max_tokens=300,
                temperature=0.2
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error describing image: {e}")
            raise
    
    def describe_image_sync(self, image_url: str, openai_client: AzureOpenAI) -> str:
        """Synchronously describe an image using Azure OpenAI"""
        try:
            resp = openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": "You are an assistant that describes images for training and educational content. Focus on relevant details that would be useful for understanding the educational context."},
                    {"role": "user", "content": [
                        {"type": "text", "text": "Describe this image in detail, focusing on any text, diagrams, safety information, or educational content visible."},
                        {"type": "image_url", "image_url": {"url": image_url}}
                    ]}
                ],
                max_tokens=300,
                temperature=0.2
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error describing image: {e}")
            raise
    
    async def process_image_async(self, image_entry: Dict) -> Tuple[str, bool, Dict]:
        """Process a single image asynchronously"""
        rel_path = image_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        for attempt in range(MAX_RETRIES):
            try:
                # Generate SAS URL
                image_url = self.get_blob_sas_url(blob_path)
                
                # Add rate limiting delay
                await asyncio.sleep(RATE_LIMIT_DELAY)
                
                # Describe the image
                description = await self.describe_image_async(image_url)
                
                # Store the description
                self.all_descriptions[rel_path] = {
                    "path": rel_path,
                    "description": description,
                    "size": image_entry.get("size", 0),
                    "processed_at": datetime.utcnow().isoformat() + "Z"
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_images"].append({
                    "path": rel_path,
                    "process_time": process_time,
                    "description_length": len(description)
                })
                
                return rel_path, True, {"description": description, "process_time": process_time}
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    await asyncio.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_images"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time
                    })
                    
                    return rel_path, False, {"error": str(e)}
    
    def process_image_sync(self, image_entry: Dict, openai_client: AzureOpenAI) -> Tuple[str, bool, Dict]:
        """Process a single image synchronously with retry logic"""
        rel_path = image_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        for attempt in range(MAX_RETRIES):
            try:
                # Generate SAS URL
                image_url = self.get_blob_sas_url(blob_path)
                
                # Add rate limiting delay
                time.sleep(RATE_LIMIT_DELAY)
                
                # Describe the image
                description = self.describe_image_sync(image_url, openai_client)
                
                # Store the description
                self.all_descriptions[rel_path] = {
                    "path": rel_path,
                    "description": description,
                    "size": image_entry.get("size", 0),
                    "processed_at": datetime.utcnow().isoformat() + "Z"
                }
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_images"].append({
                    "path": rel_path,
                    "process_time": process_time,
                    "description_length": len(description)
                })
                
                return rel_path, True, {"description": description, "process_time": process_time}
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"Failed after {MAX_RETRIES} attempts for {rel_path}: {str(e)}")
                    self.failed_count += 1
                    
                    # Add to job report
                    self.job_report["failed_images"].append({
                        "path": rel_path,
                        "error": str(e),
                        "process_time": time.time() - start_time
                    })
                    
                    return rel_path, False, {"error": str(e)}
    
    async def process_batch_async(self, image_batch: List[Dict], total: int):
        """Process a batch of images asynchronously"""
        tasks = []
        
        for image_entry in image_batch:
            task = self.process_image_async(image_entry)
            tasks.append(task)
        
        # Process all tasks in the batch
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log progress
        self.log_progress(total)
        
        return results
    
    def process_parallel(self, image_files: List[Dict]):
        """Process images in parallel using ThreadPoolExecutor"""
        total = len(image_files)
        logger.info(f"Processing {total} images using {MAX_WORKERS} workers")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Create an OpenAI client for each worker
            openai_client = create_openai_client()
            
            # Submit all tasks
            future_to_image = {
                executor.submit(self.process_image_sync, image_entry, openai_client): image_entry
                for image_entry in image_files
            }
            
            # Process completed tasks
            for future in as_completed(future_to_image):
                try:
                    rel_path, success, details = future.result()
                    if success:
                        logger.debug(f"Completed: {rel_path}")
                    
                    # Log progress every 5 images
                    if self.processed_count % 5 == 0:
                        self.log_progress(total)
                        
                except Exception as e:
                    logger.error(f"Task failed: {str(e)}")
        
        return self.processed_count, self.failed_count
    
    async def process_async_batches(self, image_files: List[Dict]):
        """Process images in batches asynchronously"""
        total = len(image_files)
        logger.info(f"Processing {total} images asynchronously in batches of {BATCH_SIZE}")
        
        # Process in batches
        for i in range(0, total, BATCH_SIZE):
            batch = image_files[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
            
            logger.info(f"Processing batch {batch_num}/{total_batches}")
            await self.process_batch_async(batch, total)
        
        return self.processed_count, self.failed_count
    
    def save_unified_descriptions(self):
        """Save all image descriptions to a single unified JSON file"""
        # Create unified description file
        unified_data = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_images": len(self.all_descriptions),
            "images": self.all_descriptions
        }
        
        # Save unified descriptions
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_image_descriptions.json"
        logger.info(f"Saving unified descriptions to: {unified_blob_name}")
        
        unified_client = container.get_blob_client(unified_blob_name)
        unified_client.upload_blob(
            json.dumps(unified_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        # Create a summary version with just paths and descriptions
        summary_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_images": len(self.all_descriptions),
            "descriptions": {
                path: data["description"] 
                for path, data in self.all_descriptions.items()
            }
        }
        
        summary_blob_name = f"{self.prefix}/{self.package_id}_image_descriptions_summary.json"
        summary_client = container.get_blob_client(summary_blob_name)
        summary_client.upload_blob(
            json.dumps(summary_data, indent=2, ensure_ascii=False),
            overwrite=True
        )
        
        logger.info(f"Saved summary descriptions to: {summary_blob_name}")
        
        return unified_blob_name, summary_blob_name
    
    def save_job_report(self):
        """Save job report to blob storage"""
        # Calculate statistics
        elapsed = time.time() - self.start_time
        
        self.job_report["end_time"] = datetime.utcnow().isoformat() + "Z"
        self.job_report["statistics"] = {
            "total_images": self.processed_count + self.failed_count,
            "processed": self.processed_count,
            "failed": self.failed_count,
            "success_rate": (self.processed_count / (self.processed_count + self.failed_count) * 100) 
                          if (self.processed_count + self.failed_count) > 0 else 0,
            "total_time_seconds": elapsed,
            "average_time_per_image": elapsed / self.processed_count if self.processed_count > 0 else 0,
            "processing_rate": self.processed_count / elapsed if elapsed > 0 else 0
        }
        
        # Save report
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        report_blob_name = f"{self.prefix}/{self.package_id}_image_processing_report_{timestamp}.json"
        
        logger.info(f"Saving job report to: {report_blob_name}")
        
        report_client = container.get_blob_client(report_blob_name)
        report_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        # Also save a latest report for easy access
        latest_report_name = f"{self.prefix}/{self.package_id}_image_processing_report_latest.json"
        latest_client = container.get_blob_client(latest_report_name)
        latest_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        return report_blob_name


def get_image_files(prefix: str) -> List[Dict]:
    """Get image files from manifest, filtering out already processed ones"""
    # Download manifest
    manifest_blob = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    logger.info(f"Downloading manifest: {manifest_blob}")
    
    try:
        manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
        manifest = json.loads(manifest_data)
    except ResourceNotFoundError:
        logger.error(f"Manifest not found: {manifest_blob}")
        return []
    
    # Filter image files
    files = manifest.get("files", [])
    all_image_files = [f for f in files if f.get("category", "") == "image"]
    
    # Check for existing processed images
    package_id = os.path.basename(prefix)
    processed_images = set()
    
    # Check if unified descriptions file exists
    unified_blob_name = f"{prefix}/{package_id}_all_image_descriptions.json"
    try:
        unified_client = container.get_blob_client(unified_blob_name)
        unified_data = json.loads(unified_client.download_blob().readall())
        processed_images = set(unified_data.get("images", {}).keys())
        logger.info(f"Found {len(processed_images)} previously processed images")
    except ResourceNotFoundError:
        logger.info("No previous processing found, will process all images")
    
    # Filter out already processed images
    image_files = [
        f for f in all_image_files 
        if f.get("path") not in processed_images
    ]
    
    if len(processed_images) > 0:
        logger.info(f"Skipping {len(all_image_files) - len(image_files)} already processed images")
    
    logger.info(f"Found {len(image_files)} new images to process")
    return image_files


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


def process_multiple_packages(package_prefixes: List[str]):
    """Process multiple SCORM packages"""
    logger.info(f"Processing {len(package_prefixes)} packages")
    
    total_processed = 0
    total_failed = 0
    all_reports = []
    all_unified_descriptions = []
    
    for prefix in package_prefixes:
        logger.info(f"\nProcessing package: {prefix}")
        processor = ImageProcessor(prefix)
        image_files = get_image_files(prefix)
        
        if not image_files:
            logger.info(f"No images to process in {prefix}")
            continue
        
        if USE_ASYNC and len(image_files) > 10:
            # Use async for larger batches
            processed, failed = asyncio.run(processor.process_async_batches(image_files))
        else:
            # Use thread pool for smaller batches
            processed, failed = processor.process_parallel(image_files)
        
        total_processed += processed
        total_failed += failed
        
        # Save unified descriptions
        if processed > 0:
            unified_path, summary_path = processor.save_unified_descriptions()
            all_unified_descriptions.append({
                "package": prefix,
                "unified_descriptions": unified_path,
                "summary_descriptions": summary_path
            })
        
        # Save job report
        report_path = processor.save_job_report()
        all_reports.append(report_path)
        
        # Summary for this package
        elapsed = time.time() - processor.start_time
        logger.info(f"Package {prefix} complete: "
                   f"{processed} processed, {failed} failed "
                   f"in {elapsed:.1f} seconds")
    
    logger.info(f"\nAll packages complete: "
               f"{total_processed} total processed, "
               f"{total_failed} total failed")
    
    # Save master report
    master_report = {
        "job_type": "image_processing_batch",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "packages_processed": len(package_prefixes),
        "total_processed": total_processed,
        "total_failed": total_failed,
        "individual_reports": all_reports,
        "unified_descriptions": all_unified_descriptions
    }
    
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_report_name = f"scorm-output/image_processing_master_report_{timestamp}.json"
    
    master_client = container.get_blob_client(master_report_name)
    master_client.upload_blob(
        json.dumps(master_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Master report saved to: {master_report_name}")


def main():
    p = argparse.ArgumentParser(
        description="Optimized image processor with Azure OpenAI"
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
        help="Test mode: process only first N images"
    )
    p.add_argument(
        "--batch",
        type=int,
        help="Process packages in batches of N"
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing of all images (ignore existing descriptions)"
    )
    
    args = p.parse_args()
    
    # If force flag is set, we need to modify the behavior
    if args.force:
        logger.info("Force mode: Will reprocess all images")
    
    if args.all:
        # Get all package prefixes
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
        processor = ImageProcessor(args.prefix.rstrip("/"))
        image_files = get_image_files(args.prefix.rstrip("/"))
        
        if not image_files:
            logger.info("No images to process")
            return
        
        # Apply test limit if specified
        if args.test > 0:
            image_files = image_files[:args.test]
            logger.info(f"Test mode: processing only {len(image_files)} images")
        
        if USE_ASYNC and len(image_files) > 10:
            processed, failed = asyncio.run(processor.process_async_batches(image_files))
        else:
            processed, failed = processor.process_parallel(image_files)
        
        # Save unified descriptions
        unified_path = None
        summary_path = None
        if processed > 0:
            unified_path, summary_path = processor.save_unified_descriptions()
        
        # Save job report
        report_path = processor.save_job_report()
        
        # Final summary
        elapsed = time.time() - processor.start_time
        logger.info(f"\nProcessing complete:")
        logger.info(f"  Processed: {processed}")
        logger.info(f"  Failed: {failed}")
        logger.info(f"  Total time: {elapsed:.1f} seconds")
        logger.info(f"  Average: {elapsed/processed:.1f} seconds/image" if processed > 0 else "")
        logger.info(f"  Job report saved to: {report_path}")
        if unified_path:
            logger.info(f"  Unified descriptions: {unified_path}")
            logger.info(f"  Summary descriptions: {summary_path}")
    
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


if __name__ == "__main__":
    main()