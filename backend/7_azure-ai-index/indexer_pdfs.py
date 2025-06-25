import json
import os
import logging
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime
from tqdm import tqdm
import time

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from scorm_indexer import ScormContentIndexer

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class PDFOnlyIndexer(ScormContentIndexer):
    """Specialized indexer for PDF content only"""
    
    def __init__(self):
        super().__init__()
        self.pdf_processed_file = self.checkpoint_dir / "pdf_processed_docs.json"
        self.pdf_processed = self.load_pdf_processed()
    
    def load_pdf_processed(self) -> set:
        """Load PDF-specific processed document IDs"""
        if self.pdf_processed_file.exists():
            with open(self.pdf_processed_file, 'r') as f:
                return set(json.load(f))
        return set()
    
    def save_pdf_processed(self):
        """Save PDF-specific processed document IDs"""
        with open(self.pdf_processed_file, 'w') as f:
            json.dump(list(self.pdf_processed), f)
    
    def index_pdfs_from_manifest(self):
        """Index only PDF content from the master manifest"""
        logger.info("Loading master manifest to find PDF extracts...")
        
        # Load master manifest
        try:
            master_manifest_blob = "scorm-output/MASTER_MANIFEST.json"
            manifest_data = json.loads(
                self.container.get_blob_client(master_manifest_blob).download_blob().readall()
            )
        except Exception as e:
            logger.error(f"Error loading master manifest: {e}")
            return
        
        packages = manifest_data.get("packages", {})
        
        # Find packages with PDF extracts
        packages_with_pdfs = []
        for package_id, package_data in packages.items():
            if package_data.get("content_extracts", {}).get("pdf"):
                packages_with_pdfs.append((package_id, package_data))
        
        logger.info(f"Found {len(packages_with_pdfs)} packages with PDF extracts")
        
        if not packages_with_pdfs:
            logger.warning("No packages found with PDF extracts!")
            return
        
        # Process PDFs only
        all_pdf_chunks = []
        
        logger.info("\n" + "="*60)
        logger.info("PHASE 1: Extracting PDF content")
        logger.info("="*60)
        
        with tqdm(total=len(packages_with_pdfs), desc="Processing PDFs") as pbar:
            for package_id, package_data in packages_with_pdfs:
                pbar.set_description(f"Processing {package_id}")
                
                try:
                    # Get package title
                    package_title = ""
                    if package_data.get("manifest"):
                        package_title = package_data["manifest"].get("title", package_id)
                    
                    # Get PDF extract blob
                    pdf_blob = package_data["content_extracts"]["pdf"]
                    
                    # Download and parse PDF data
                    pdf_data = json.loads(
                        self.container.get_blob_client(pdf_blob).download_blob().readall()
                    )
                    
                    # Process PDF extracts
                    pdf_chunks = self.process_pdf_extract(package_id, package_title, pdf_data)
                    
                    # Filter out already processed PDFs
                    new_chunks = [chunk for chunk in pdf_chunks if chunk.id not in self.pdf_processed]
                    
                    if new_chunks:
                        all_pdf_chunks.extend(new_chunks)
                        pbar.set_postfix({"new_chunks": len(all_pdf_chunks)})
                    
                    pbar.update(1)
                    
                except Exception as e:
                    logger.error(f"Error processing PDFs for package {package_id}: {e}")
                    pbar.update(1)
        
        logger.info(f"\nTotal new PDF chunks to index: {len(all_pdf_chunks)}")
        
        if not all_pdf_chunks:
            logger.info("No new PDF content to index!")
            return
        
        # Generate embeddings
        logger.info("\n" + "="*60)
        logger.info("PHASE 2: Generating embeddings for PDFs")
        logger.info("="*60)
        
        with tqdm(total=len(all_pdf_chunks), desc="Generating embeddings") as pbar:
            for i in range(0, len(all_pdf_chunks), 10):
                batch = all_pdf_chunks[i:i+10]
                self.generate_embeddings_batch(batch)
                pbar.update(len(batch))
        
        # Convert to documents and fix any issues
        logger.info("\nPreparing PDF documents for indexing...")
        pdf_documents = []
        
        for chunk in all_pdf_chunks:
            doc = self.create_search_document(chunk)
            
            # Ensure all required fields are properly set
            doc = self.fix_document_for_indexing(doc)
            
            pdf_documents.append(doc)
        
        # Index the documents
        logger.info(f"\n" + "="*60)
        logger.info(f"PHASE 3: Indexing {len(pdf_documents)} PDF documents")
        logger.info("="*60)
        
        total_succeeded = 0
        total_failed = 0
        batch_size = 100
        
        # Create batches
        batches = [pdf_documents[i:i + batch_size] for i in range(0, len(pdf_documents), batch_size)]
        
        with tqdm(total=len(pdf_documents), desc="Indexing PDFs") as pbar:
            for batch_num, batch in enumerate(batches):
                pbar.set_description(f"Indexing batch {batch_num + 1}/{len(batches)}")
                
                results = self.index_documents_batch(batch)
                total_succeeded += results['succeeded']
                total_failed += results['failed']
                
                # Track successfully indexed PDFs
                for doc in batch:
                    if doc['id'] not in self.processed_docs:
                        self.pdf_processed.add(doc['id'])
                
                pbar.update(len(batch))
                pbar.set_postfix({
                    "succeeded": total_succeeded,
                    "failed": total_failed
                })
                
                time.sleep(0.5)
        
        # Save progress
        self.save_pdf_processed()
        
        logger.info(f"\n✅ PDF indexing complete!")
        logger.info(f"  - PDF documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        if total_succeeded > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(pdf_documents) * 100):.1f}%")
        
        # Save PDF indexing report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "pdf_documents_processed": len(pdf_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "packages_with_pdfs": len(packages_with_pdfs)
        }
        
        report_blob_name = f"scorm-output/pdf_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        report_client = self.container.get_blob_client(report_blob_name)
        report_client.upload_blob(json.dumps(report, indent=2), overwrite=True)
        
        logger.info(f"Report saved to: {report_blob_name}")
    
    def fix_document_for_indexing(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """Fix document to ensure it meets Azure Search requirements"""
        # Ensure required fields are not None
        required_fields = ['id', 'packageId', 'packageTitle', 'filePath', 
                          'fileName', 'contentType', 'fileExtension', 'content']
        
        for field in required_fields:
            if field not in doc or doc[field] is None:
                if field == 'packageTitle' and 'packageId' in doc:
                    doc[field] = doc['packageId'].replace('-', ' ').replace('_', ' ').title()
                elif field == 'fileName' and 'filePath' in doc:
                    doc[field] = os.path.basename(doc['filePath'])
                elif field == 'fileExtension':
                    doc[field] = '.pdf'
                elif field == 'contentType':
                    doc[field] = 'pdf'
                else:
                    doc[field] = ''
        
        # Fix collections
        for field in ['keywords', 'topics', 'tags', 'authors']:
            if field in doc and doc[field] is None:
                doc[field] = []
        
        # Fix timestamps
        for field in ['processingTimestamp', 'lastUpdated']:
            if field in doc and (doc[field] is None or doc[field] == ''):
                doc[field] = datetime.utcnow().isoformat() + 'Z'
        
        # Fix metadata
        if 'metadata' in doc:
            if not isinstance(doc['metadata'], str):
                try:
                    doc['metadata'] = json.dumps(doc['metadata'])
                except:
                    doc['metadata'] = '{}'
        
        return doc

def main():
    """Main function to index PDFs only"""
    try:
        indexer = PDFOnlyIndexer()
        indexer.index_pdfs_from_manifest()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()