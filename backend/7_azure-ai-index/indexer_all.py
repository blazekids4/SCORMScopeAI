import os
import sys
import json
import subprocess
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Tuple
import time

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class IndexerOrchestrator:
    """Orchestrates running all individual indexers"""
    
    def __init__(self):
        # Azure Storage settings
        self.blob_conn_str = os.getenv("BLOB_CONN_STR")
        self.container_name = os.getenv("INPUT_CONTAINER")
        self.index_name = os.getenv("AZURE_SEARCH_INDEX_NAME", "SCORMScopeAI-scorm-content")
        
        if not all([self.blob_conn_str, self.container_name]):
            raise ValueError("Missing required environment variables for blob storage")
        
        # Initialize blob client
        self.blob_service = BlobServiceClient.from_connection_string(self.blob_conn_str)
        self.container = self.blob_service.get_container_client(self.container_name)
        
        # Define indexers and their scripts
        self.indexers = [
            {
                "name": "Text",
                "script": "indexer_text.py",
                "emoji": "📄",
                "description": "Text content from HTML, TXT files"
            },
            {
                "name": "PDF",
                "script": "indexer_pdfs.py",
                "emoji": "📑",
                "description": "PDF document content"
            },
            {
                "name": "Image",
                "script": "indexer_images.py",
                "emoji": "🖼️",
                "description": "Image descriptions and metadata"
            },
            {
                "name": "Audio",
                "script": "indexer_audio.py",
                "emoji": "🎵",
                "description": "Audio transcriptions"
            },
            {
                "name": "Video",
                "script": "indexer_video.py",
                "emoji": "🎬",
                "description": "Video transcripts and insights"
            }
        ]
        
        # Track results
        self.results = {}
        self.start_time = None
        self.end_time = None
    
    def run_indexer(self, indexer_info: Dict[str, str]) -> Tuple[bool, Dict[str, Any]]:
        """Run a single indexer script and capture results"""
        name = indexer_info["name"]
        script = indexer_info["script"]
        emoji = indexer_info["emoji"]
        
        logger.info(f"\n{'='*60}")
        logger.info(f"{emoji} Running {name} Indexer")
        logger.info(f"{'='*60}")
        logger.info(f"Description: {indexer_info['description']}")
        logger.info(f"Script: {script}")
        
        start_time = datetime.utcnow()
        
        try:
            # Get the current script directory
            script_dir = Path(__file__).parent
            script_path = script_dir / script
            
            if not script_path.exists():
                logger.error(f"❌ Script not found: {script_path}")
                return False, {
                    "status": "failed",
                    "error": f"Script not found: {script}",
                    "duration_seconds": 0
                }
            
            # Run the indexer script
            logger.info(f"🚀 Executing: python {script} --index-name {self.index_name}")
            
            result = subprocess.run(
                [sys.executable, str(script_path), "--index-name", self.index_name],
                capture_output=True,
                text=True,
                cwd=script_dir
            )
            
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            if result.returncode == 0:
                logger.info(f"✅ {name} indexer completed successfully!")
                logger.info(f"⏱️ Duration: {duration:.1f} seconds")
                
                # Try to find and load the report
                report_data = self.find_latest_report(name.lower())
                
                return True, {
                    "status": "success",
                    "duration_seconds": duration,
                    "stdout": result.stdout,
                    "report": report_data
                }
            else:
                logger.error(f"❌ {name} indexer failed with return code: {result.returncode}")
                logger.error(f"Error output: {result.stderr}")
                
                return False, {
                    "status": "failed",
                    "return_code": result.returncode,
                    "duration_seconds": duration,
                    "stdout": result.stdout,
                    "stderr": result.stderr
                }
                
        except Exception as e:
            logger.error(f"❌ Exception running {name} indexer: {e}")
            return False, {
                "status": "error",
                "error": str(e),
                "duration_seconds": (datetime.utcnow() - start_time).total_seconds()
            }
    
    def find_latest_report(self, indexer_type: str) -> Optional[Dict[str, Any]]:
        """Find the latest report for a given indexer type"""
        try:
            # Look for reports in the indexing_reports folder
            report_prefix = f"indexing_reports/{indexer_type}_indexing_report_"
            
            latest_report = None
            latest_timestamp = None
            
            for blob in self.container.list_blobs(name_starts_with=report_prefix):
                # Extract timestamp from filename
                blob_name = blob.name
                if blob_name.endswith(".json"):
                    if latest_timestamp is None or blob.last_modified > latest_timestamp:
                        latest_timestamp = blob.last_modified
                        latest_report = blob_name
            
            if latest_report:
                # Load and return the report
                report_data = json.loads(
                    self.container.get_blob_client(latest_report).download_blob().readall()
                )
                logger.info(f"📊 Found report: {latest_report}")
                return report_data
            
        except Exception as e:
            logger.warning(f"Could not load report for {indexer_type}: {e}")
        
        return None
    
    def run_all_indexers(self, skip_types: List[str] = None):
        """Run all indexers in sequence"""
        self.start_time = datetime.utcnow()
        logger.info(f"\n{'#'*60}")
        logger.info(f"🚀 SCORM Content Indexing Orchestrator")
        logger.info(f"{'#'*60}")
        logger.info(f"Index Name: {self.index_name}")
        logger.info(f"Started at: {self.start_time.isoformat()}")
        
        skip_types = skip_types or []
        
        # Run each indexer
        for indexer in self.indexers:
            if indexer["name"].lower() in [s.lower() for s in skip_types]:
                logger.info(f"\n⏭️ Skipping {indexer['name']} indexer (as requested)")
                self.results[indexer["name"]] = {
                    "status": "skipped",
                    "reason": "User requested skip"
                }
                continue
            
            success, result = self.run_indexer(indexer)
            self.results[indexer["name"]] = result
            
            # Add a small delay between indexers
            if indexer != self.indexers[-1]:  # Not the last one
                logger.info("\n⏳ Waiting 5 seconds before next indexer...")
                time.sleep(5)
        
        self.end_time = datetime.utcnow()
        
        # Generate final report
        self.generate_final_report()
    
    def generate_final_report(self):
        """Generate a comprehensive final report"""
        duration = (self.end_time - self.start_time).total_seconds()
        
        # Count successes and failures
        successful = sum(1 for r in self.results.values() if r.get("status") == "success")
        failed = sum(1 for r in self.results.values() if r.get("status") in ["failed", "error"])
        skipped = sum(1 for r in self.results.values() if r.get("status") == "skipped")
        
        # Aggregate document counts
        total_documents_indexed = 0
        total_documents_failed = 0
        
        for name, result in self.results.items():
            if result.get("report"):
                report = result["report"]
                total_documents_indexed += report.get("indexed", 0)
                total_documents_failed += report.get("failed", 0)
        
        # Create final report
        final_report = {
            "orchestration_id": datetime.utcnow().strftime("%Y%m%d_%H%M%S"),
            "index_name": self.index_name,
            "start_time": self.start_time.isoformat() + "Z",
            "end_time": self.end_time.isoformat() + "Z",
            "duration_seconds": duration,
            "duration_formatted": f"{int(duration // 60)}m {int(duration % 60)}s",
            "indexers_run": len(self.indexers) - skipped,
            "indexers_successful": successful,
            "indexers_failed": failed,
            "indexers_skipped": skipped,
            "total_documents_indexed": total_documents_indexed,
            "total_documents_failed": total_documents_failed,
            "indexer_results": {}
        }
        
        # Add individual indexer results
        for name, result in self.results.items():
            final_report["indexer_results"][name] = {
                "status": result.get("status"),
                "duration_seconds": result.get("duration_seconds", 0),
                "documents_indexed": result.get("report", {}).get("indexed", 0) if result.get("report") else 0,
                "documents_failed": result.get("report", {}).get("failed", 0) if result.get("report") else 0,
                "error": result.get("error", result.get("stderr", ""))[:500] if result.get("status") != "success" else None
            }
        
        # Display summary
        logger.info(f"\n{'#'*60}")
        logger.info(f"📊 INDEXING ORCHESTRATION COMPLETE")
        logger.info(f"{'#'*60}")
        logger.info(f"Total Duration: {final_report['duration_formatted']}")
        logger.info(f"Indexers Run: {final_report['indexers_run']}")
        logger.info(f"✅ Successful: {successful}")
        logger.info(f"❌ Failed: {failed}")
        logger.info(f"⏭️ Skipped: {skipped}")
        logger.info(f"\n📈 Documents Summary:")
        logger.info(f"  - Total Indexed: {total_documents_indexed:,}")
        logger.info(f"  - Total Failed: {total_documents_failed:,}")
        
        # Display per-indexer summary
        logger.info(f"\n📋 Per-Indexer Results:")
        for name, result in self.results.items():
            status_emoji = {
                "success": "✅",
                "failed": "❌",
                "error": "💥",
                "skipped": "⏭️"
            }.get(result.get("status"), "❓")
            
            logger.info(f"  {status_emoji} {name}: {result.get('status')}")
            if result.get("report"):
                report = result["report"]
                indexed = report.get("indexed", 0)
                failed = report.get("failed", 0)
                if indexed > 0 or failed > 0:
                    logger.info(f"     - Documents: {indexed} indexed, {failed} failed")
        
        # Save final report
        report_blob_name = f"indexing_reports/orchestration_report_{final_report['orchestration_id']}.json"
        try:
            self.container.upload_blob(
                name=report_blob_name,
                data=json.dumps(final_report, indent=2),
                overwrite=True
            )
            logger.info(f"\n📄 Final report saved to: {report_blob_name}")
        except Exception as e:
            logger.error(f"❌ Failed to save final report: {e}")
        
        return final_report

def main():
    """Main function to orchestrate all indexers"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Orchestrate all SCORM content indexers')
    parser.add_argument('--skip', nargs='+', choices=['text', 'pdf', 'image', 'audio', 'video'],
                       help='Skip specific indexer types')
    parser.add_argument('--index-name', type=str, default="SCORMScopeAI-scorm-content",
                       help='Name of the search index')
    
    args = parser.parse_args()
    
    # Set the index name in environment for child processes
    if args.index_name:
        os.environ["AZURE_SEARCH_INDEX_NAME"] = args.index_name
    
    try:
        orchestrator = IndexerOrchestrator()
        orchestrator.run_all_indexers(skip_types=args.skip)
        
    except Exception as e:
        logger.error(f"❌ Fatal error in orchestrator: {e}")
        raise

if __name__ == "__main__":
    main()