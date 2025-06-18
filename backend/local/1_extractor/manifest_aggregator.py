import os
import json
import asyncio
from typing import List, Dict, Any, Tuple
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
import logging

from azure.storage.blob import BlobServiceClient
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()

# Configuration
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
OUTPUT_PREFIX   = os.getenv("OUTPUT_PREFIX", "scorm-output")
MAX_WORKERS=8
BATCH_SIZE=20
USE_ASYNC= True  # Use async processing for large numbers of manifests

# Azure Blob clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)


class ManifestAggregator:
    """Aggregates individual SCORM manifests into a master manifest"""
    
    def __init__(self):
        self.packages = []
        self.statistics = defaultdict(int)
        self.file_type_stats = defaultdict(int)
        self.errors = []
        
    def add_package(self, package_data: Dict[str, Any], blob_path: str):
        """Add a package to the master manifest"""
        try:
            package_id = package_data.get("packageId", "unknown")
            files = package_data.get("files", [])
            
            # Calculate package statistics
            total_size = sum(f.get("size", 0) for f in files)
            file_count = len(files)
            
            # Count file types
            file_categories = defaultdict(int)
            for f in files:
                category = f.get("category", "other")
                ext = f.get("extension", "unknown")
                file_categories[category] += 1
                self.file_type_stats[ext] += 1
            
            package_entry = {
                "packageId": package_id,
                "manifestPath": blob_path,
                "fileCount": file_count,
                "totalSize": total_size,
                "fileCategories": dict(file_categories),
                "processedAt": datetime.utcnow().isoformat() + "Z"
            }
            
            self.packages.append(package_entry)
            
            # Update global statistics
            self.statistics["totalPackages"] += 1
            self.statistics["totalFiles"] += file_count
            self.statistics["totalSize"] += total_size
            
            for category, count in file_categories.items():
                self.statistics[f"total_{category}_files"] += count
                
        except Exception as e:
            self.errors.append({
                "blob_path": blob_path,
                "error": str(e)
            })
            logger.error(f"Error processing manifest {blob_path}: {e}")
    
    def generate_master_manifest(self) -> Dict[str, Any]:
        """Generate the master manifest with all aggregated data"""
        return {
            "metadata": {
                "generatedAt": datetime.utcnow().isoformat() + "Z",
                "outputPrefix": OUTPUT_PREFIX,
                "totalPackages": self.statistics["totalPackages"],
                "totalFiles": self.statistics["totalFiles"],
                "totalSize": self.statistics["totalSize"],
                "totalSizeMB": round(self.statistics["totalSize"] / (1024 * 1024), 2)
            },
            "statistics": {
                "fileCategories": {
                    "text": self.statistics.get("total_text_files", 0),
                    "image": self.statistics.get("total_image_files", 0),
                    "audio": self.statistics.get("total_audio_files", 0),
                    "video": self.statistics.get("total_video_files", 0),
                    "pdf": self.statistics.get("total_pdf_files", 0),
                    "other": self.statistics.get("total_other_files", 0)
                },
                "topFileTypes": self._get_top_file_types(10),
                "averagePackageSize": round(
                    self.statistics["totalSize"] / max(self.statistics["totalPackages"], 1), 2
                ),
                "averageFilesPerPackage": round(
                    self.statistics["totalFiles"] / max(self.statistics["totalPackages"], 1), 2
                )
            },
            "packages": sorted(self.packages, key=lambda x: x["packageId"]),
            "errors": self.errors
        }
    
    def _get_top_file_types(self, limit: int) -> List[Dict[str, Any]]:
        """Get the most common file types"""
        sorted_types = sorted(
            self.file_type_stats.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:limit]
        
        return [
            {"extension": ext, "count": count} 
            for ext, count in sorted_types
        ]


async def download_manifest_async(blob_path: str) -> Tuple[str, Dict[str, Any]]:
    """Asynchronously download and parse a manifest"""
    async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
        async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
        
        try:
            blob_client = async_container.get_blob_client(blob_path)
            data = await blob_client.download_blob()
            content = await data.readall()
            manifest = json.loads(content)
            return blob_path, manifest
        except Exception as e:
            logger.error(f"Error downloading {blob_path}: {e}")
            return blob_path, None


async def process_manifests_async(manifest_paths: List[str], aggregator: ManifestAggregator):
    """Process all manifests asynchronously"""
    tasks = []
    
    # Create download tasks
    for path in manifest_paths:
        task = download_manifest_async(path)
        tasks.append(task)
    
    # Process results as they complete
    total = len(tasks)
    completed = 0
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"Task failed: {result}")
        else:
            blob_path, manifest = result
            if manifest:
                aggregator.add_package(manifest, blob_path)
                completed += 1
                
                if completed % 10 == 0 or completed == total:
                    logger.info(f"Progress: {completed}/{total} manifests processed")


def process_manifests_parallel(manifest_paths: List[str], aggregator: ManifestAggregator):
    """Process manifests in parallel using ThreadPoolExecutor"""
    def download_and_parse(blob_path: str) -> Tuple[str, Dict[str, Any]]:
        try:
            blob_client = container.get_blob_client(blob_path)
            data = blob_client.download_blob().readall()
            manifest = json.loads(data)
            return blob_path, manifest
        except Exception as e:
            logger.error(f"Error downloading {blob_path}: {e}")
            return blob_path, None
    
    total = len(manifest_paths)
    completed = 0
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # Submit all tasks
        future_to_path = {
            executor.submit(download_and_parse, path): path 
            for path in manifest_paths
        }
        
        # Process as they complete
        for future in as_completed(future_to_path):
            blob_path, manifest = future.result()
            
            if manifest:
                aggregator.add_package(manifest, blob_path)
                completed += 1
                
                if completed % 10 == 0 or completed == total:
                    logger.info(f"Progress: {completed}/{total} manifests processed")


def get_all_manifest_paths() -> List[str]:
    """Get all manifest file paths from blob storage"""
    manifest_paths = []
    
    logger.info(f"Scanning for manifests in {OUTPUT_PREFIX}/")
    
    # List all blobs in the output prefix
    blobs = container.list_blobs(name_starts_with=f"{OUTPUT_PREFIX}/")
    
    for blob in blobs:
        # Check if it's a manifest file
        if blob.name.endswith("_manifest.json"):
            manifest_paths.append(blob.name)
    
    logger.info(f"Found {len(manifest_paths)} manifest files")
    return manifest_paths


def save_master_manifest(master_manifest: Dict[str, Any]):
    """Save the master manifest to blob storage"""
    # Generate filename with timestamp
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_manifest_path = f"{OUTPUT_PREFIX}/master_manifest_{timestamp}.json"
    latest_manifest_path = f"{OUTPUT_PREFIX}/master_manifest_latest.json"
    
    # Convert to JSON
    manifest_json = json.dumps(master_manifest, indent=2, ensure_ascii=False)
    
    # Upload timestamped version
    logger.info(f"Uploading master manifest to {master_manifest_path}")
    blob_client = container.get_blob_client(master_manifest_path)
    blob_client.upload_blob(manifest_json, overwrite=True)
    
    # Upload latest version
    logger.info(f"Uploading latest manifest to {latest_manifest_path}")
    blob_client_latest = container.get_blob_client(latest_manifest_path)
    blob_client_latest.upload_blob(manifest_json, overwrite=True)
    
    # Create a summary file for quick reference
    summary = {
        "lastUpdated": master_manifest["metadata"]["generatedAt"],
        "totalPackages": master_manifest["metadata"]["totalPackages"],
        "totalFiles": master_manifest["metadata"]["totalFiles"],
        "totalSizeMB": master_manifest["metadata"]["totalSizeMB"],
        "masterManifestPath": master_manifest_path
    }
    
    summary_path = f"{OUTPUT_PREFIX}/manifest_summary.json"
    logger.info(f"Uploading summary to {summary_path}")
    summary_blob = container.get_blob_client(summary_path)
    summary_blob.upload_blob(json.dumps(summary, indent=2), overwrite=True)


def print_summary(master_manifest: Dict[str, Any]):
    """Print a summary of the master manifest"""
    meta = master_manifest["metadata"]
    stats = master_manifest["statistics"]
    
    logger.info("\n" + "="*60)
    logger.info("MASTER MANIFEST SUMMARY")
    logger.info("="*60)
    logger.info(f"Total Packages: {meta['totalPackages']}")
    logger.info(f"Total Files: {meta['totalFiles']:,}")
    logger.info(f"Total Size: {meta['totalSizeMB']:,.2f} MB")
    logger.info(f"\nAverage Package Size: {stats['averagePackageSize']:,.2f} bytes")
    logger.info(f"Average Files per Package: {stats['averageFilesPerPackage']:.1f}")
    
    logger.info("\nFile Categories:")
    for category, count in stats["fileCategories"].items():
        if count > 0:
            logger.info(f"  {category}: {count:,}")
    
    logger.info("\nTop File Types:")
    for ft in stats["topFileTypes"][:5]:
        logger.info(f"  .{ft['extension']}: {ft['count']:,}")
    
    if master_manifest["errors"]:
        logger.info(f"\nErrors encountered: {len(master_manifest['errors'])}")
    
    logger.info("="*60 + "\n")


def main():
    """Main entry point"""
    start_time = datetime.utcnow()
    
    # Get all manifest paths
    manifest_paths = get_all_manifest_paths()
    
    if not manifest_paths:
        logger.warning("No manifest files found")
        return
    
    # Create aggregator
    aggregator = ManifestAggregator()
    
    # Process manifests
    logger.info(f"Processing {len(manifest_paths)} manifests...")
    
    if USE_ASYNC and len(manifest_paths) > 50:
        # Use async for large numbers of manifests
        logger.info("Using asynchronous processing")
        asyncio.run(process_manifests_async(manifest_paths, aggregator))
    else:
        # Use thread pool for smaller numbers
        logger.info("Using parallel processing")
        process_manifests_parallel(manifest_paths, aggregator)
    
    # Generate master manifest
    logger.info("Generating master manifest...")
    master_manifest = aggregator.generate_master_manifest()
    
    # Save to blob storage
    save_master_manifest(master_manifest)
    
    # Print summary
    print_summary(master_manifest)
    
    # Calculate total time
    end_time = datetime.utcnow()
    duration = (end_time - start_time).total_seconds()
    logger.info(f"Total processing time: {duration:.1f} seconds")


if __name__ == "__main__":
    main()