import json
import os
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
from tqdm import tqdm
import logging
import hashlib

from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.models import IndexingResult
from azure.core.credentials import AzureKeyCredential
from openai import AzureOpenAI
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ImageIndexer:
    """Dedicated indexer for SCORM image descriptions and metadata"""
    
    def __init__(self, 
                 blob_connection_string: str = None,
                 container_name: str = None,
                 search_endpoint: str = None,
                 search_key: str = None,
                 index_name: str = None,
                 openai_endpoint: str = None,
                 openai_key: str = None,
                 embedding_model: str = None):
        
        # Get from environment variables if not provided
        self.blob_conn_str = blob_connection_string or os.getenv("BLOB_CONN_STR")
        self.container_name = container_name or os.getenv("INPUT_CONTAINER")
        self.search_endpoint = search_endpoint or os.getenv("AZURE_SEARCH_ENDPOINT")
        self.search_key = search_key or os.getenv("AZURE_SEARCH_KEY")
        self.index_name = index_name or "SCORMScopeAI-scorm-content"
        self.openai_endpoint = openai_endpoint or os.getenv("AZURE_OPENAI_ENDPOINT")
        self.openai_key = openai_key or os.getenv("AZURE_OPENAI_API_KEY")
        self.embedding_model = embedding_model or os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002")
        self.openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")
        
        # Validate required environment variables
        if not all([self.blob_conn_str, self.container_name, self.search_endpoint, 
                    self.search_key, self.openai_endpoint, self.openai_key]):
            raise ValueError("Missing required environment variables. Please check your .env file.")
        
        logger.info(f"🔧 Initializing ImageIndexer with:")
        logger.info(f"  - Container: {self.container_name}")
        logger.info(f"  - Search Index: {self.index_name}")
        logger.info(f"  - Embedding Model: {self.embedding_model}")
        
        # Azure Storage
        self.blob_service = BlobServiceClient.from_connection_string(self.blob_conn_str)
        self.container = self.blob_service.get_container_client(self.container_name)
        
        # Azure Search
        self.search_client = SearchClient(
            endpoint=self.search_endpoint,
            index_name=self.index_name,
            credential=AzureKeyCredential(self.search_key)
        )
        self.index_client = SearchIndexClient(
            endpoint=self.search_endpoint,
            credential=AzureKeyCredential(self.search_key)
        )
        
        # OpenAI for embeddings
        self.openai_client = AzureOpenAI(
            api_version=self.openai_api_version,
            azure_endpoint=self.openai_endpoint,
            api_key=self.openai_key
        )
    
    def safe_string(self, value: Any, max_length: int = 1000) -> str:
        """Safely convert value to string and truncate if needed"""
        if value is None:
            return ""
        
        str_value = str(value).strip()
        if len(str_value) > max_length:
            str_value = str_value[:max_length-3] + "..."
        
        return str_value
    
    def generate_document_id(self, package_id: str, file_path: str, 
                           chunk_index: Optional[int] = None) -> str:
        """Generate a unique document ID for images"""
        base_string = f"image:{package_id}:{file_path}"
        if chunk_index is not None:
            base_string += f":{chunk_index}"
        return hashlib.md5(base_string.encode()).hexdigest()
    
    def chunk_text(self, text: str, chunk_size: int = 8000, overlap: int = 200) -> List[Dict[str, Any]]:
        """Split text into overlapping chunks"""
        if not text or len(text) <= chunk_size:
            return [{"text": text, "chunk_index": 0, "total_chunks": 1}]
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(text):
            end = start + chunk_size
            
            # If this isn't the last chunk, try to break at a sentence
            if end < len(text):
                last_period = text.rfind('.', start, end)
                if last_period > start + chunk_size // 2:
                    end = last_period + 1
            
            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append({
                    "text": chunk_text,
                    "chunk_index": chunk_index,
                    "total_chunks": 0  # Will be updated after all chunks are created
                })
                chunk_index += 1
            
            start = end - overlap if end < len(text) else end
        
        # Update total_chunks for all chunks
        for chunk in chunks:
            chunk["total_chunks"] = len(chunks)
        
        return chunks
    
    def get_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding for text"""
        try:
            if not text or len(text.strip()) == 0:
                return None
                
            response = self.openai_client.embeddings.create(
                input=text,
                model=self.embedding_model
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Error getting embedding: {e}")
            return None
    
    def find_image_files(self) -> Dict[str, List[str]]:
        """Find all image-related JSON files in the container"""
        image_files = {
            "descriptions": [],          # *_image_descriptions.json
            "processing_reports": [],    # image_processing_report_*.json
            "summaries": []             # *_image_summary.json (if exists)
        }
        
        logger.info("🔍 Searching for image description files...")
        
        blob_count = 0
        for blob in self.container.list_blobs():
            blob_count += 1
            blob_name = blob.name
            
            # Image descriptions (main files to index)
            if blob_name.endswith("_image_descriptions.json"):
                image_files["descriptions"].append(blob_name)
                logger.info(f"🖼️ Found image descriptions: {blob_name}")
            
            # Processing reports
            elif "image_processing_report" in blob_name and blob_name.endswith(".json"):
                image_files["processing_reports"].append(blob_name)
                logger.info(f"📊 Found processing report: {blob_name}")
            
            # Summary files (if any)
            elif blob_name.endswith("_image_summary.json"):
                image_files["summaries"].append(blob_name)
                logger.info(f"📋 Found summary: {blob_name}")
        
        logger.info(f"📊 Scanned {blob_count} blobs total")
        for file_type, files in image_files.items():
            logger.info(f"  - {file_type}: {len(files)} files")
        
        return image_files
    
    def extract_package_id_from_filename(self, filename: str) -> str:
        """Extract package ID from filename"""
        # Remove path and extension
        basename = os.path.basename(filename)
        
        # Remove common suffixes
        suffixes_to_remove = [
            "_image_descriptions.json",
            "_image_summary.json",
            "_image_processing_report_latest.json",
            "_image_processing_report.json"
        ]
        
        package_id = basename
        for suffix in suffixes_to_remove:
            if package_id.endswith(suffix):
                package_id = package_id[:-len(suffix)]
                break
        
        return package_id
    
    def process_image_descriptions(self, package_id: str, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process image descriptions from extracted data"""
        documents = []
        
        # Get images dictionary
        images = data.get("images", {})
        if not images:
            logger.warning(f"  ⚠️ No images found for {package_id}")
            return documents
        
        logger.info(f"  🖼️ Processing {len(images)} images")
        
        for image_path, image_info in images.items():
            # Get description and metadata
            description = image_info.get("description", "")
            alt_text = image_info.get("alt_text", "")
            title = image_info.get("title", "")
            context = image_info.get("context", "")
            
            # Combine all text content
            combined_content = []
            
            if description:
                combined_content.append(f"Description: {description}")
            if alt_text:
                combined_content.append(f"Alt Text: {alt_text}")
            if title:
                combined_content.append(f"Title: {title}")
            if context:
                combined_content.append(f"Context: {context}")
            
            # Skip if no content
            if not combined_content:
                logger.debug(f"    ⚠️ No content for {image_path}")
                continue
            
            content = "\n".join(combined_content)
            logger.info(f"    🖼️ Processing {image_path} ({len(content)} chars)")
            
            # Create metadata
            metadata = {
                "has_description": bool(description),
                "has_alt_text": bool(alt_text),
                "has_title": bool(title),
                "has_context": bool(context),
                "image_type": image_info.get("type", "unknown"),
                "dimensions": image_info.get("dimensions", {}),
                "sas_url": image_info.get("sas_url", "")
            }
            
            # Chunk the content if needed
            chunks = self.chunk_text(content)
            
            for chunk_info in chunks:
                doc = self.create_image_document(
                    package_id=package_id,
                    file_path=image_path,
                    content=chunk_info["text"],
                    chunk_index=chunk_info["chunk_index"],
                    total_chunks=chunk_info["total_chunks"],
                    metadata=metadata,
                    extraction_date=data.get("extraction_date", "")
                )
                
                if doc:
                    documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} documents from image descriptions")
        return documents
    
    def create_image_document(self, 
                            package_id: str,
                            file_path: str, 
                            content: str,
                            chunk_index: int,
                            total_chunks: int,
                            metadata: Dict[str, Any],
                            extraction_date: str = "") -> Optional[Dict[str, Any]]:
        """Create a search document for image content"""
        
        if not content or len(content.strip()) < 10:
            return None
        
        # Generate unique ID
        doc_id = self.generate_document_id(package_id, file_path, chunk_index)
        
        # Get file extension
        file_extension = os.path.splitext(file_path)[1].lower()
        if not file_extension:
            file_extension = ".jpg"  # Default to jpg if no extension
        
        # Get embedding
        embedding = self.get_embedding(content)
        
        # Create document - matching multimedia indexer schema
        doc = {
            "@search.action": "upload",
            "id": doc_id,
            "packageId": self.safe_string(package_id),
            "packageTitle": self.safe_string(package_id.replace("_", " ").title()),
            "filePath": self.safe_string(file_path),
            "fileName": self.safe_string(os.path.basename(file_path)),
            "contentType": "image",
            "fileExtension": file_extension,
            "content": self.safe_string(content, max_length=32000),  # Azure Search limit
            "chunkIndex": chunk_index,
            "totalChunks": total_chunks,
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps({
                "extraction_date": extraction_date,
                "media_type": "image_description",
                "source_file": file_path,
                **metadata
            })
        }
        
        # Add embedding if available
        if embedding:
            doc["contentVector"] = embedding
        
        return doc
    
    def index_image_content(self):
        """Index all image content"""
        logger.info("🖼️ Starting image content indexing...")
        
        # Find all image files
        image_files = self.find_image_files()
        
        if not image_files["descriptions"]:
            logger.error("❌ No image description files found!")
            return None
        
        all_documents = []
        packages_processed = set()
        
        # Process image description files
        for desc_file in image_files["descriptions"]:
            logger.info(f"🖼️ Processing image description file: {desc_file}")
            
            try:
                # Load data
                data = json.loads(
                    self.container.get_blob_client(desc_file).download_blob().readall()
                )
                
                package_id = self.extract_package_id_from_filename(desc_file)
                logger.info(f"  📦 Package ID: {package_id}")
                packages_processed.add(package_id)
                
                # Process image descriptions
                docs = self.process_image_descriptions(package_id, data)
                all_documents.extend(docs)
                
            except Exception as e:
                logger.error(f"❌ Error processing {desc_file}: {e}")
        
        if not all_documents:
            logger.warning("⚠️ No image documents found to index!")
            return None
        
        # Remove duplicates by ID
        unique_docs = {}
        for doc in all_documents:
            unique_docs[doc["id"]] = doc
        
        all_documents = list(unique_docs.values())
        logger.info(f"📊 Total unique documents to index: {len(all_documents)}")
        
        # Index documents in batches
        batch_size = 50
        total_succeeded = 0
        total_failed = 0
        
        batches = [all_documents[i:i + batch_size] for i in range(0, len(all_documents), batch_size)]
        
        with tqdm(total=len(all_documents), desc="Indexing images") as pbar:
            for batch_num, batch in enumerate(batches):
                try:
                    logger.info(f"📤 Uploading batch {batch_num + 1}/{len(batches)} ({len(batch)} documents)")
                    
                    results = self.search_client.upload_documents(documents=batch)
                    
                    # Count results
                    batch_succeeded = sum(1 for r in results if r.succeeded)
                    batch_failed = len(batch) - batch_succeeded
                    
                    total_succeeded += batch_succeeded
                    total_failed += batch_failed
                    
                    if batch_failed > 0:
                        logger.warning(f"  ⚠️ Batch {batch_num + 1}: {batch_succeeded} succeeded, {batch_failed} failed")
                        for result in results:
                            if not result.succeeded:
                                logger.error(f"    ❌ Failed to index {result.key}: {result.error_message}")
                    else:
                        logger.info(f"  ✅ Batch {batch_num + 1}: All {batch_succeeded} documents indexed")
                    
                    pbar.update(len(batch))
                    pbar.set_postfix({
                        "succeeded": total_succeeded,
                        "failed": total_failed
                    })
                    
                except Exception as e:
                    logger.error(f"❌ Error uploading batch {batch_num + 1}: {e}")
                    total_failed += len(batch)
                    pbar.update(len(batch))
        
        # Final report
        logger.info(f"\n🖼️ Image indexing complete!")
        logger.info(f"  - Documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        logger.info(f"  - Packages processed: {len(packages_processed)}")
        if len(all_documents) > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        # Save indexing report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_image_documents": len(all_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "success_rate": total_succeeded / len(all_documents) * 100 if all_documents else 0,
            "index_name": self.index_name,
            "packages_processed": list(packages_processed),
            "files_processed": {
                "descriptions": len(image_files["descriptions"]),
                "processing_reports": len(image_files["processing_reports"]),
                "summaries": len(image_files["summaries"])
            }
        }
        
        # Save report to blob storage
        report_blob_name = f"indexing_reports/image_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        try:
            self.container.upload_blob(
                name=report_blob_name,
                data=json.dumps(report, indent=2),
                overwrite=True
            )
            logger.info(f"📋 Report saved to: {report_blob_name}")
        except Exception as e:
            logger.error(f"❌ Failed to save report: {e}")
        
        return report

def main():
    """Main function to run image indexing"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index image content to Azure AI Search')
    parser.add_argument('--index-name', type=str, default="SCORMScopeAI-scorm-content",
                       help='Name of the search index')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Create indexer using environment variables
        indexer = ImageIndexer(index_name=args.index_name)
        
        # Run indexing
        result = indexer.index_image_content()
        
        if result:
            logger.info("🎉 Image indexing completed successfully!")
        else:
            logger.error("💥 Image indexing failed!")
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()