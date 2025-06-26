import os
import json
import asyncio
import argparse
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from datetime import datetime
import logging
from functools import partial
import time
from pathlib import Path

from dotenv import load_dotenv
from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.aio import DocumentIntelligenceClient as AsyncDocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeResult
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
    load_dotenv()  # Try current directory
    logger.info("Loading .env from current directory")

BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
AZURE_DOC_INTEL_ENDPOINT = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
AZURE_DOC_INTEL_KEY      = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")

# Performance tuning parameters
MAX_WORKERS=4
BATCH_SIZE=5
USE_ASYNC = os.getenv("USE_ASYNC", "true").lower() == "true"
MAX_RETRIES=3
RETRY_DELAY=2
if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_DOC_INTEL_ENDPOINT, AZURE_DOC_INTEL_KEY]):
    missing = []
    if not BLOB_CONN_STR: missing.append("BLOB_CONN_STR")
    if not INPUT_CONTAINER: missing.append("INPUT_CONTAINER")
    if not AZURE_DOC_INTEL_ENDPOINT: missing.append("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
    if not AZURE_DOC_INTEL_KEY: missing.append("AZURE_DOCUMENT_INTELLIGENCE_KEY")
    
    raise RuntimeError(f"Missing environment variables: {', '.join(missing)}\n"
                      f"Please ensure .env file exists at {env_path} or in current directory")

# Initialize clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)

# Document Intelligence client factory for thread safety
def create_doc_client():
    return DocumentIntelligenceClient(
        endpoint=AZURE_DOC_INTEL_ENDPOINT,
        credential=AzureKeyCredential(AZURE_DOC_INTEL_KEY)
    )


class PDFProcessor:
    """Optimized PDF processor with batching and parallel processing"""
    
    def __init__(self, prefix: str):
        self.prefix = prefix.rstrip("/")
        self.package_id = os.path.basename(self.prefix)
        self.processed_count = 0
        self.failed_count = 0
        self.start_time = time.time()
        self.all_extracts = []  # Collect all extracts for unified output
        self.job_report = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "start_time": datetime.utcnow().isoformat() + "Z",
            "processed_files": [],
            "failed_files": [],
            "statistics": {}
        }
        
    def log_progress(self, total: int, message: str = ""):
        """Log processing progress"""
        elapsed = time.time() - self.start_time
        rate = self.processed_count / elapsed if elapsed > 0 else 0
        eta = (total - self.processed_count) / rate if rate > 0 else 0
        
        logger.info(f"Progress: {self.processed_count}/{total} "
                   f"(Failed: {self.failed_count}) "
                   f"Rate: {rate:.1f} PDFs/sec "
                   f"ETA: {eta:.0f}s {message}")
    
    
    def serialize_analyze_result(self, result: AnalyzeResult) -> Dict:
        """Convert AnalyzeResult to serializable dictionary"""
        try:
            result_dict = {
                "api_version": getattr(result, "api_version", None),
                "model_id": getattr(result, "model_id", None),
                "content": getattr(result, "content", ""),  # This gets ALL text including CSS
                "pages": [],
                "tables": [],
                "paragraphs": [],
                "styles": [],
                "readable_content": ""  # Add this for cleaned content
            }
            
            # Extract only readable text from pages
            readable_text = []
            
            if hasattr(result, "pages") and result.pages:
                for page in result.pages:
                    page_text = []
                    
                    # Extract lines which typically contain the actual content
                    if hasattr(page, "lines") and page.lines:
                        for line in page.lines:
                            line_content = getattr(line, "content", "").strip()
                            # Filter out CSS/JavaScript patterns
                            if line_content and not self._is_code_content(line_content):
                                page_text.append(line_content)
                    
                    if page_text:
                        readable_text.append("\n".join(page_text))
            
            # Join all readable content
            result_dict["readable_content"] = "\n\n".join(readable_text)
            
            # Extract paragraphs for better text structure
            if hasattr(result, "paragraphs") and result.paragraphs:
                for paragraph in result.paragraphs:
                    para_content = getattr(paragraph, "content", "").strip()
                    if para_content and len(para_content) > 20:  # Filter short fragments
                        result_dict["paragraphs"].append({
                            "content": para_content,
                            "role": getattr(paragraph, "role", None),
                            "page_number": getattr(paragraph.bounding_regions[0], "page_number", None) if hasattr(paragraph, "bounding_regions") and paragraph.bounding_regions else None
                        })
            
            # Extract tables
            if hasattr(result, "tables") and result.tables:
                for table in result.tables:
                    table_dict = {
                        "row_count": getattr(table, "row_count", 0),
                        "column_count": getattr(table, "column_count", 0),
                        "cells": []
                    }
                    
                    if hasattr(table, "cells") and table.cells:
                        for cell in table.cells:
                            table_dict["cells"].append({
                                "content": getattr(cell, "content", ""),
                                "row_index": getattr(cell, "row_index", None),
                                "column_index": getattr(cell, "column_index", None)
                            })
                    
                    result_dict["tables"].append(table_dict)

            return result_dict
        
        except Exception as e:
            logger.error(f"Error serializing result: {e}")
            return {
                "error": f"Serialization error: {str(e)}",
                "content": getattr(result, "content", "")
            }
    
    def _is_code_content(self, text: str) -> bool:
        """Check if text appears to be code/CSS/JavaScript"""
        code_indicators = [
            "{", "}", ";", "/*", "*/", "//",  # CSS/JS syntax
            ".css", ".js", "function", "var", "const",  # Common code keywords
            "background:", "position:", "display:",  # CSS properties
            "@media", "@import", "!important"  # CSS directives
        ]
        
        # Check for multiple indicators
        indicator_count = sum(1 for indicator in code_indicators if indicator in text)
        
        # If line has multiple code indicators, it's probably code
        return indicator_count >= 2 or text.strip().startswith(".")
    
    async def process_pdf_async(self, pdf_entry: Dict) -> Tuple[str, bool, Dict]:
        """Process a single PDF asynchronously"""
        rel_path = pdf_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        try:
            # Download PDF asynchronously
            async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
                async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
                blob_client = async_container.get_blob_client(blob_path)
                
                download_stream = await blob_client.download_blob()
                pdf_bytes = await download_stream.readall()
            
            # Process with Document Intelligence (async)
            async with AsyncDocumentIntelligenceClient(
                endpoint=AZURE_DOC_INTEL_ENDPOINT,
                credential=AzureKeyCredential(AZURE_DOC_INTEL_KEY)
            ) as async_doc_client:
                
                poller = await async_doc_client.begin_analyze_document(
                    "prebuilt-read",  # Changed from "prebuilt-layout" for better text extraction
                    pdf_bytes
                )
                result = await poller.result()
                
                # Serialize the result
                layout_dict = self.serialize_analyze_result(result)
                
                # Add to collected extracts
                self.all_extracts.append({
                    "source_pdf": rel_path,
                    "processed_at": datetime.utcnow().isoformat() + "Z",
                    "content": layout_dict.get("readable_content", ""),
                    "paragraphs": layout_dict.get("paragraphs", []),
                    "tables": layout_dict.get("tables", []),
                    "full_extract": layout_dict  # Optional: include full extract
                })
            
            # Upload individual result (optional - can be disabled)
            base = os.path.splitext(os.path.basename(rel_path))[0]
            json_blob = f"{self.prefix}/{base}_layout.json"
            
            async with AsyncBlobServiceClient.from_connection_string(BLOB_CONN_STR) as async_blob_service:
                async_container = async_blob_service.get_container_client(INPUT_CONTAINER)
                out_client = async_container.get_blob_client(json_blob)
                
                await out_client.upload_blob(
                    json.dumps(layout_dict, indent=2),
                    overwrite=True
                )
            
            process_time = time.time() - start_time
            self.processed_count += 1
            
            # Add to job report
            self.job_report["processed_files"].append({
                "path": rel_path,
                "output_path": json_blob,
                "process_time": process_time,
                "size": pdf_entry.get("size", 0)
            })
            
            return rel_path, True, {"json_blob": json_blob, "process_time": process_time}
            
        except Exception as e:
            logger.error(f"Error processing {rel_path}: {str(e)}")
            self.failed_count += 1
            
            # Add to job report
            self.job_report["failed_files"].append({
                "path": rel_path,
                "error": str(e),
                "process_time": time.time() - start_time
            })
            
            return rel_path, False, {"error": str(e)}
    
    def process_pdf_sync(self, pdf_entry: Dict, doc_client: DocumentIntelligenceClient) -> Tuple[str, bool, Dict]:
        """Process a single PDF synchronously with retry logic"""
        rel_path = pdf_entry["path"]
        blob_path = f"{self.prefix}/{rel_path}"
        start_time = time.time()
        
        for attempt in range(MAX_RETRIES):
            try:
                # Download PDF
                blob_client = container.get_blob_client(blob_path)
                pdf_bytes = blob_client.download_blob().readall()
                
                # Process with Document Intelligence
                poller = doc_client.begin_analyze_document(
                    "prebuilt-read",  # Changed from "prebuilt-layout" for better text extraction
                    pdf_bytes
                )
                result = poller.result()
                
                # Serialize the result
                layout_dict = self.serialize_analyze_result(result)
                
                # Add to collected extracts
                self.all_extracts.append({
                    "source_pdf": rel_path,
                    "processed_at": datetime.utcnow().isoformat() + "Z",
                    "content": layout_dict.get("readable_content", ""),
                    "paragraphs": layout_dict.get("paragraphs", []),
                    "tables": layout_dict.get("tables", []),
                    "full_extract": layout_dict  # Optional: include full extract
                })
                
                # Upload individual result (optional - can be disabled)
                base = os.path.splitext(os.path.basename(rel_path))[0]
                json_blob = f"{self.prefix}/{base}_layout.json"
                out_client = container.get_blob_client(json_blob)
                out_client.upload_blob(
                    json.dumps(layout_dict, indent=2),
                    overwrite=True
                )
                
                process_time = time.time() - start_time
                self.processed_count += 1
                
                # Add to job report
                self.job_report["processed_files"].append({
                    "path": rel_path,
                    "output_path": json_blob,
                    "process_time": process_time,
                    "size": pdf_entry.get("size", 0)
                })
                
                return rel_path, True, {"json_blob": json_blob, "process_time": process_time}
                
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"Retry {attempt + 1}/{MAX_RETRIES} for {rel_path}: {str(e)}")
                    time.sleep(RETRY_DELAY * (attempt + 1))  # Exponential backoff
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
    
    async def process_batch_async(self, pdf_batch: List[Dict], total: int):
        """Process a batch of PDFs asynchronously"""
        tasks = []
        
        for pdf_entry in pdf_batch:
            task = self.process_pdf_async(pdf_entry)
            tasks.append(task)
        
        # Process all tasks in the batch
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log progress
        self.log_progress(total)
        
        return results
    
    def process_parallel(self, pdf_files: List[Dict]):
        """Process PDFs in parallel using ThreadPoolExecutor"""
        total = len(pdf_files)
        logger.info(f"Processing {total} PDFs using {MAX_WORKERS} workers")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Create a document client for each worker
            doc_client = create_doc_client()
            
            # Submit all tasks
            future_to_pdf = {
                executor.submit(self.process_pdf_sync, pdf_entry, doc_client): pdf_entry
                for pdf_entry in pdf_files
            }
            
            # Process completed tasks
            for future in as_completed(future_to_pdf):
                try:
                    rel_path, success, details = future.result()
                    if success:
                        logger.debug(f"Completed: {rel_path}")
                    
                    # Log progress every 5 PDFs
                    if self.processed_count % 5 == 0:
                        self.log_progress(total)
                        
                except Exception as e:
                    logger.error(f"Task failed: {str(e)}")
        
        return self.processed_count, self.failed_count
    
    async def process_async_batches(self, pdf_files: List[Dict]):
        """Process PDFs in batches asynchronously"""
        total = len(pdf_files)
        logger.info(f"Processing {total} PDFs asynchronously in batches of {BATCH_SIZE}")
        
        # Process in batches
        for i in range(0, total, BATCH_SIZE):
            batch = pdf_files[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
            
            logger.info(f"Processing batch {batch_num}/{total_batches}")
            await self.process_batch_async(batch, total)
        
        return self.processed_count, self.failed_count
    
    def save_unified_extract(self):
        """Save all PDF extracts to a single unified JSON file"""
        # Create unified extract with all content
        unified_data = {
            "package_id": self.package_id,
            "prefix": self.prefix,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_pdfs": len(self.all_extracts),
            "pdfs": self.all_extracts
        }
        
        # Save unified extract
        unified_blob_name = f"{self.prefix}/{self.package_id}_all_pdf_extracts.json"
        logger.info(f"Saving unified extract to: {unified_blob_name}")
        
        unified_client = container.get_blob_client(unified_blob_name)
        unified_client.upload_blob(
            json.dumps(unified_data, indent=2),
            overwrite=True
        )
        
        # Create a text-only version for easier consumption
        text_only_data = {
            "package_id": self.package_id,
            "extraction_date": datetime.utcnow().isoformat() + "Z",
            "total_pdfs": len(self.all_extracts),
            "documents": []
        }
        
        # Organize text by document
        for extract in self.all_extracts:
            doc_data = {
                "source": extract['source_pdf'],
                "content": extract['content'],
                "paragraphs": [p['content'] for p in extract.get('paragraphs', [])],
                "tables": extract.get('tables', [])
            }
            text_only_data["documents"].append(doc_data)
        
        # Also create a single combined text file
        combined_text = []
        for extract in self.all_extracts:
            combined_text.append(f"=== DOCUMENT: {extract['source_pdf']} ===\n")
            combined_text.append(extract['content'])
            combined_text.append("\n\n")
        
        text_only_data["combined_text"] = "\n".join(combined_text)
        
        text_blob_name = f"{self.prefix}/{self.package_id}_all_pdf_text.json"
        text_client = container.get_blob_client(text_blob_name)
        text_client.upload_blob(
            json.dumps(text_only_data, indent=2),
            overwrite=True
        )
        
        logger.info(f"Saved text-only extract to: {text_blob_name}")
        
        return unified_blob_name, text_blob_name
    
    def save_job_report(self):
        """Save job report to blob storage"""
        # Calculate statistics
        elapsed = time.time() - self.start_time
        
        self.job_report["end_time"] = datetime.utcnow().isoformat() + "Z"
        self.job_report["statistics"] = {
            "total_files": self.processed_count + self.failed_count,
            "processed": self.processed_count,
            "failed": self.failed_count,
            "success_rate": (self.processed_count / (self.processed_count + self.failed_count) * 100) 
                          if (self.processed_count + self.failed_count) > 0 else 0,
            "total_time_seconds": elapsed,
            "average_time_per_file": elapsed / self.processed_count if self.processed_count > 0 else 0,
            "processing_rate": self.processed_count / elapsed if elapsed > 0 else 0
        }
        
        # Save report
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        report_blob_name = f"{self.prefix}/{self.package_id}_pdf_processing_report_{timestamp}.json"
        
        logger.info(f"Saving job report to: {report_blob_name}")
        
        report_client = container.get_blob_client(report_blob_name)
        report_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        # Also save a latest report for easy access
        latest_report_name = f"{self.prefix}/{self.package_id}_pdf_processing_report_latest.json"
        latest_client = container.get_blob_client(latest_report_name)
        latest_client.upload_blob(
            json.dumps(self.job_report, indent=2),
            overwrite=True
        )
        
        return report_blob_name


def get_pdf_files(prefix: str) -> List[Dict]:
    """Get PDF files from manifest with caching"""
    # Download manifest
    manifest_blob = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    logger.info(f"Downloading manifest: {manifest_blob}")
    
    try:
        manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
        manifest = json.loads(manifest_data)
    except ResourceNotFoundError:
        logger.error(f"Manifest not found: {manifest_blob}")
        return []
    
    # Filter PDF files
    files = manifest.get("files", [])
    pdf_files = [f for f in files if f.get("extension", "").lower() == "pdf"]
    
    # Check which PDFs have already been processed
    unprocessed = []
    for pdf in pdf_files:
        base = os.path.splitext(os.path.basename(pdf["path"]))[0]
        json_blob = f"{prefix}/{base}_layout.json"
        
        # Check if result already exists
        blob_client = container.get_blob_client(json_blob)
        if not blob_client.exists():
            unprocessed.append(pdf)
        else:
            logger.debug(f"Skipping already processed: {pdf['path']}")
    
    logger.info(f"Found {len(pdf_files)} PDFs, {len(unprocessed)} need processing")
    return unprocessed


def process_multiple_packages(package_prefixes: List[str]):
    """Process multiple SCORM packages in parallel"""
    logger.info(f"Processing {len(package_prefixes)} packages")
    
    total_processed = 0
    total_failed = 0
    all_reports = []
    all_unified_extracts = []
    
    for prefix in package_prefixes:
        logger.info(f"\nProcessing package: {prefix}")
        processor = PDFProcessor(prefix)
        pdf_files = get_pdf_files(prefix)
        
        if not pdf_files:
            logger.info(f"No PDFs to process in {prefix}")
            continue
        
        if USE_ASYNC and len(pdf_files) > 10:
            # Use async for larger batches
            processed, failed = asyncio.run(processor.process_async_batches(pdf_files))
        else:
            # Use thread pool for smaller batches
            processed, failed = processor.process_parallel(pdf_files)
        
        total_processed += processed
        total_failed += failed
        
        # Save unified extract
        if processed > 0:
            unified_path, text_path = processor.save_unified_extract()
            all_unified_extracts.append({
                "package": prefix,
                "unified_extract": unified_path,
                "text_extract": text_path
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
        "job_type": "pdf_processing_batch",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "packages_processed": len(package_prefixes),
        "total_processed": total_processed,
        "total_failed": total_failed,
        "individual_reports": all_reports,
        "unified_extracts": all_unified_extracts
    }
    
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    master_report_name = f"scorm-output/pdf_processing_master_report_{timestamp}.json"
    
    master_client = container.get_blob_client(master_report_name)
    master_client.upload_blob(
        json.dumps(master_report, indent=2),
        overwrite=True
    )
    
    logger.info(f"Master report saved to: {master_report_name}")


def main():
    p = argparse.ArgumentParser(
        description="Optimized PDF processor with Document Intelligence"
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
    args = p.parse_args()
    
    if args.all:
        # Get all package prefixes
        prefixes = set()
        blobs = container.list_blobs(name_starts_with="scorm-output/")
        
        for blob in blobs:
            parts = blob.name.split('/')
            if len(parts) >= 2:
                prefix = f"{parts[0]}/{parts[1]}"
                prefixes.add(prefix)
        
        process_multiple_packages(sorted(list(prefixes)))
    
    elif args.prefix:
        processor = PDFProcessor(args.prefix.rstrip("/"))
        pdf_files = get_pdf_files(args.prefix.rstrip("/"))
        
        if not pdf_files:
            logger.info("No PDFs to process")
            return
        
        if USE_ASYNC and len(pdf_files) > 10:
            processed, failed = asyncio.run(processor.process_async_batches(pdf_files))
        else:
            processed, failed = processor.process_parallel(pdf_files)
        
        # Save unified extract
        unified_path = None
        text_path = None
        if processed > 0:
            unified_path, text_path = processor.save_unified_extract()
        
        # Save job report
        report_path = processor.save_job_report()
        
        # Final summary
        elapsed = time.time() - processor.start_time
        logger.info(f"\nProcessing complete:")
        logger.info(f"  Processed: {processed}")
        logger.info(f"  Failed: {failed}")
        logger.info(f"  Total time: {elapsed:.1f} seconds")
        logger.info(f"  Average: {elapsed/processed:.1f} seconds/PDF" if processed > 0 else "")
        logger.info(f"  Job report saved to: {report_path}")
        if unified_path:
            logger.info(f"  Unified extract: {unified_path}")
            logger.info(f"  Text-only extract: {text_path}")
    
    else:
        p.print_help()


if __name__ == "__main__":
    main()