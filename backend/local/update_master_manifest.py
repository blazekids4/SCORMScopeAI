import os
import json
import logging
from datetime import datetime
from typing import Dict, List, Set
from pathlib import Path
from collections import defaultdict

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()
BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")

if not BLOB_CONN_STR or not INPUT_CONTAINER:
    raise RuntimeError("Missing BLOB_CONN_STR or INPUT_CONTAINER in .env")

# Initialize clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)


class MasterManifestUpdater:
    """Updates master manifest and summary after processing runs"""
    
    def __init__(self):
        self.packages_data = {}
        self.processing_stats = defaultdict(lambda: defaultdict(int))
        
    def collect_package_data(self):
        """Collect data from all packages"""
        logger.info("Collecting package data...")
        
        # Get all packages
        packages = set()
        blobs = container.list_blobs(name_starts_with="scorm-output/")
        
        for blob in blobs:
            if "_manifest.json" in blob.name:
                prefix = blob.name.rsplit("/", 1)[0]
                packages.add(prefix)
        
        logger.info(f"Found {len(packages)} packages")
        
        for prefix in sorted(packages):
            package_id = os.path.basename(prefix)
            self.packages_data[package_id] = {
                "prefix": prefix,
                "manifest": None,
                "processing_status": {},
                "latest_reports": {},
                "content_extracts": {},
                "manifest_file_counts": defaultdict(int),
                "processed_file_counts": defaultdict(int),
                "processing_details": {}
            }
            
            # Load manifest
            try:
                manifest_blob = f"{prefix}/{package_id}_manifest.json"
                manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
                manifest = json.loads(manifest_data)
                self.packages_data[package_id]["manifest"] = manifest
                
                # Count files by type from manifest
                for file_entry in manifest.get("files", []):
                    category = file_entry.get("category", "other")
                    self.packages_data[package_id]["manifest_file_counts"][category] += 1
                    
            except Exception as e:
                logger.warning(f"Failed to load manifest for {package_id}: {e}")
                continue
            
            # Check processing status for each type
            self._check_text_processing(prefix, package_id)
            self._check_pdf_processing(prefix, package_id)
            self._check_image_processing(prefix, package_id)
            self._check_audio_processing(prefix, package_id)
            self._check_video_processing(prefix, package_id)
    
    def _check_text_processing(self, prefix: str, package_id: str):
        """Check text processing status"""
        try:
            # Check for text index
            text_blob = f"{prefix}/{package_id}_text.json"
            if container.get_blob_client(text_blob).exists():
                self.packages_data[package_id]["processing_status"]["text"] = "completed"
                self.packages_data[package_id]["content_extracts"]["text"] = text_blob
                
                # Get actual processed count from the text index
                try:
                    text_data = json.loads(container.get_blob_client(text_blob).download_blob().readall())
                    processed_count = len(text_data)
                    self.packages_data[package_id]["processed_file_counts"]["text"] = processed_count
                    self.processing_stats["text"]["total_files_processed"] += processed_count
                    self.processing_stats["text"]["packages_completed"] += 1
                except:
                    pass
                    
                # Get details from latest report if available
                report_blob = f"{prefix}/{package_id}_text_processing_report_latest.json"
                try:
                    if container.get_blob_client(report_blob).exists():
                        report_data = json.loads(container.get_blob_client(report_blob).download_blob().readall())
                        self.packages_data[package_id]["processing_details"]["text"] = {
                            "processed": report_data.get("processed", 0),
                            "skipped": report_data.get("skipped", 0),
                            "failed": report_data.get("failed", 0),
                            "processing_time_seconds": report_data.get("processing_time_seconds", 0)
                        }
                except:
                    pass
            else:
                self.packages_data[package_id]["processing_status"]["text"] = "not_processed"
                self.processing_stats["text"]["packages_not_processed"] += 1
        except Exception as e:
            logger.error(f"Error checking text processing for {package_id}: {e}")
    
    def _check_pdf_processing(self, prefix: str, package_id: str):
        """Check PDF processing status"""
        try:
            # Check for PDF extracts
            pdf_blob = f"{prefix}/{package_id}_all_pdf_extracts.json"
            
            if container.get_blob_client(pdf_blob).exists():
                self.packages_data[package_id]["processing_status"]["pdf"] = "completed"
                self.packages_data[package_id]["content_extracts"]["pdf"] = pdf_blob
                
                # Get actual processed count
                try:
                    pdf_data = json.loads(container.get_blob_client(pdf_blob).download_blob().readall())
                    processed_count = len(pdf_data.get("pdfs", {}))
                    self.packages_data[package_id]["processed_file_counts"]["pdf"] = processed_count
                    self.processing_stats["pdf"]["total_files_processed"] += processed_count
                    self.processing_stats["pdf"]["packages_completed"] += 1
                except:
                    pass
                    
                # Get details from latest report
                report_blob = f"{prefix}/{package_id}_pdf_processing_report_latest.json"
                try:
                    if container.get_blob_client(report_blob).exists():
                        report_data = json.loads(container.get_blob_client(report_blob).download_blob().readall())
                        stats = report_data.get("statistics", {})
                        self.packages_data[package_id]["processing_details"]["pdf"] = {
                            "processed": stats.get("processed", 0),
                            "skipped": stats.get("skipped", 0),
                            "failed": stats.get("failed", 0),
                            "processing_time_hours": stats.get("total_time_hours", 0)
                        }
                except:
                    pass
            else:
                # Check if package has PDFs to process
                if self.packages_data[package_id]["manifest_file_counts"].get("pdf", 0) > 0:
                    self.packages_data[package_id]["processing_status"]["pdf"] = "not_processed"
                    self.processing_stats["pdf"]["packages_not_processed"] += 1
                else:
                    self.packages_data[package_id]["processing_status"]["pdf"] = "no_files"
                    self.processing_stats["pdf"]["packages_no_files"] += 1
        except Exception as e:
            logger.error(f"Error checking PDF processing for {package_id}: {e}")
    
    def _check_image_processing(self, prefix: str, package_id: str):
        """Check image processing status"""
        try:
            # Check for image descriptions
            image_blob = f"{prefix}/{package_id}_all_image_descriptions.json"
            
            if container.get_blob_client(image_blob).exists():
                self.packages_data[package_id]["processing_status"]["image"] = "completed"
                self.packages_data[package_id]["content_extracts"]["image"] = image_blob
                
                # Get actual processed count
                try:
                    image_data = json.loads(container.get_blob_client(image_blob).download_blob().readall())
                    processed_count = len(image_data.get("images", {}))
                    self.packages_data[package_id]["processed_file_counts"]["image"] = processed_count
                    self.processing_stats["image"]["total_files_processed"] += processed_count
                    self.processing_stats["image"]["packages_completed"] += 1
                except:
                    pass
                    
                # Get details from latest report
                report_blob = f"{prefix}/{package_id}_image_processing_report_latest.json"
                try:
                    if container.get_blob_client(report_blob).exists():
                        report_data = json.loads(container.get_blob_client(report_blob).download_blob().readall())
                        stats = report_data.get("statistics", {})
                        self.packages_data[package_id]["processing_details"]["image"] = {
                            "processed": stats.get("processed", 0),
                            "skipped": stats.get("skipped", 0),
                            "failed": stats.get("failed", 0),
                            "processing_time_hours": stats.get("total_time_hours", 0)
                        }
                        # Add failed count to global stats
                        self.processing_stats["image"]["total_files_failed"] += stats.get("failed", 0)
                except:
                    pass
            else:
                if self.packages_data[package_id]["manifest_file_counts"].get("image", 0) > 0:
                    self.packages_data[package_id]["processing_status"]["image"] = "not_processed"
                    self.processing_stats["image"]["packages_not_processed"] += 1
                else:
                    self.packages_data[package_id]["processing_status"]["image"] = "no_files"
                    self.processing_stats["image"]["packages_no_files"] += 1
        except Exception as e:
            logger.error(f"Error checking image processing for {package_id}: {e}")
    
    def _check_audio_processing(self, prefix: str, package_id: str):
        """Check audio processing status"""
        try:
            # Check for audio transcriptions
            audio_blob = f"{prefix}/{package_id}_all_audio_transcriptions.json"
            
            if container.get_blob_client(audio_blob).exists():
                self.packages_data[package_id]["processing_status"]["audio"] = "completed"
                self.packages_data[package_id]["content_extracts"]["audio"] = audio_blob
                
                # Get actual processed count
                try:
                    audio_data = json.loads(container.get_blob_client(audio_blob).download_blob().readall())
                    processed_count = len(audio_data.get("audio_files", {}))
                    self.packages_data[package_id]["processed_file_counts"]["audio"] = processed_count
                    self.processing_stats["audio"]["total_files_processed"] += processed_count
                    self.processing_stats["audio"]["packages_completed"] += 1
                except:
                    pass
                    
                # Get details from latest report
                report_blob = f"{prefix}/{package_id}_audio_processing_report_latest.json"
                try:
                    if container.get_blob_client(report_blob).exists():
                        report_data = json.loads(container.get_blob_client(report_blob).download_blob().readall())
                        stats = report_data.get("statistics", {})
                        self.packages_data[package_id]["processing_details"]["audio"] = {
                            "processed": stats.get("processed", 0),
                            "skipped": stats.get("skipped", 0),
                            "failed": stats.get("failed", 0),
                            "processing_time_hours": stats.get("total_time_hours", 0)
                        }
                except:
                    pass
            else:
                if self.packages_data[package_id]["manifest_file_counts"].get("audio", 0) > 0:
                    self.packages_data[package_id]["processing_status"]["audio"] = "not_processed"
                    self.processing_stats["audio"]["packages_not_processed"] += 1
                else:
                    self.packages_data[package_id]["processing_status"]["audio"] = "no_files"
                    self.processing_stats["audio"]["packages_no_files"] += 1
        except Exception as e:
            logger.error(f"Error checking audio processing for {package_id}: {e}")
    
    def _check_video_processing(self, prefix: str, package_id: str):
        """Check video processing status"""
        try:
            # Check for video insights
            video_blob = f"{prefix}/{package_id}_all_video_insights.json"
            
            if container.get_blob_client(video_blob).exists():
                self.packages_data[package_id]["processing_status"]["video"] = "completed"
                self.packages_data[package_id]["content_extracts"]["video"] = video_blob
                
                # Get actual processed count
                try:
                    video_data = json.loads(container.get_blob_client(video_blob).download_blob().readall())
                    processed_count = len(video_data.get("videos", {}))
                    self.packages_data[package_id]["processed_file_counts"]["video"] = processed_count
                    self.processing_stats["video"]["total_files_processed"] += processed_count
                    self.processing_stats["video"]["packages_completed"] += 1
                except:
                    pass
                    
                # Get details from latest report
                report_blob = f"{prefix}/{package_id}_video_processing_report_latest.json"
                try:
                    if container.get_blob_client(report_blob).exists():
                        report_data = json.loads(container.get_blob_client(report_blob).download_blob().readall())
                        stats = report_data.get("statistics", {})
                        self.packages_data[package_id]["processing_details"]["video"] = {
                            "processed": stats.get("processed", 0),
                            "skipped": stats.get("skipped", 0),
                            "failed": stats.get("failed", 0),
                            "processing_time_hours": stats.get("total_time_hours", 0)
                        }
                except:
                    pass
            else:
                if self.packages_data[package_id]["manifest_file_counts"].get("video", 0) > 0:
                    self.packages_data[package_id]["processing_status"]["video"] = "not_processed"
                    self.processing_stats["video"]["packages_not_processed"] += 1
                else:
                    self.packages_data[package_id]["processing_status"]["video"] = "no_files"
                    self.processing_stats["video"]["packages_no_files"] += 1
        except Exception as e:
            logger.error(f"Error checking video processing for {package_id}: {e}")
    
    def create_master_manifest(self):
        """Create master manifest with all package information"""
        # Calculate summary statistics
        processing_summary = {}
        
        for file_type in ["text", "pdf", "image", "audio", "video"]:
            stats = self.processing_stats[file_type]
            
            processing_summary[file_type] = {
                "packages_completed": stats.get("packages_completed", 0),
                "packages_not_processed": stats.get("packages_not_processed", 0),
                "packages_no_files": stats.get("packages_no_files", 0),
                "total_files_processed": stats.get("total_files_processed", 0),
                "total_files_failed": stats.get("total_files_failed", 0)
            }
        
        master_manifest = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "total_packages": len(self.packages_data),
            "processing_summary": processing_summary,
            "packages": self.packages_data
        }
        
        # Save master manifest
        master_blob_name = "scorm-output/MASTER_MANIFEST.json"
        logger.info(f"Saving master manifest to: {master_blob_name}")
        
        master_client = container.get_blob_client(master_blob_name)
        master_client.upload_blob(
            json.dumps(master_manifest, indent=2),
            overwrite=True
        )
        
        # Create a summary version
        summary = {
            "generated_at": master_manifest["generated_at"],
            "total_packages": master_manifest["total_packages"],
            "processing_summary": processing_summary,
            "packages_list": []
        }
        
        for package_id, data in self.packages_data.items():
            package_summary = {
                "package_id": package_id,
                "prefix": data["prefix"],
                "processing_status": data["processing_status"],
                "manifest_file_counts": dict(data["manifest_file_counts"]),
                "processed_file_counts": dict(data["processed_file_counts"])
            }
            
            summary["packages_list"].append(package_summary)
        
        # Save summary
        summary_blob_name = "scorm-output/MASTER_SUMMARY.json"
        logger.info(f"Saving master summary to: {summary_blob_name}")
        
        summary_client = container.get_blob_client(summary_blob_name)
        summary_client.upload_blob(
            json.dumps(summary, indent=2),
            overwrite=True
        )
        
        return master_blob_name, summary_blob_name
    
    def run(self):
        """Run the master manifest update process"""
        logger.info("Starting master manifest update...")
        
        # Collect all package data
        self.collect_package_data()
        
        # Create and save master files
        manifest_path, summary_path = self.create_master_manifest()
        
        # Print summary
        logger.info("\n=== Master Manifest Update Complete ===")
        logger.info(f"Total packages: {len(self.packages_data)}")
        
        for process_type in ["text", "pdf", "image", "audio", "video"]:
            stats = self.processing_stats[process_type]
            
            logger.info(f"\n{process_type.upper()} Processing:")
            logger.info(f"  Packages completed: {stats.get('packages_completed', 0)}")
            logger.info(f"  Packages not processed: {stats.get('packages_not_processed', 0)}")
            logger.info(f"  Packages with no {process_type} files: {stats.get('packages_no_files', 0)}")
            logger.info(f"  Total files processed: {stats.get('total_files_processed', 0)}")
            if stats.get('total_files_failed', 0) > 0:
                logger.info(f"  Total files failed: {stats.get('total_files_failed', 0)}")
        
        logger.info(f"\nMaster manifest: {manifest_path}")
        logger.info(f"Master summary: {summary_path}")


def main():
    """Main entry point"""
    updater = MasterManifestUpdater()
    updater.run()


if __name__ == "__main__":
    main()