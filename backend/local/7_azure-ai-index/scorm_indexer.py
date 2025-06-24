import os
import json
import hashlib
from typing import List, Dict, Any, Optional, Generator
from datetime import datetime, timezone
from pathlib import Path
import pickle
import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from dataclasses import dataclass, asdict
import tiktoken

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.models import IndexingResult
from azure.core.credentials import AzureKeyCredential
from openai import AzureOpenAI
from tqdm import tqdm

load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@dataclass
class ContentChunk:
    """Represents a chunk of content to be indexed"""
    id: str
    package_id: str
    package_title: str
    file_path: str
    content_type: str
    chunk_index: int
    content: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None

class ScormContentIndexer:
    def __init__(self, index_name: str = "suncor-scorm-content", 
                 checkpoint_dir: str = "indexing_checkpoints"):
        """Initialize the indexer for SCORM content"""
        # Azure Storage settings
        self.blob_conn_str = os.getenv("BLOB_CONN_STR")
        self.container_name = os.getenv("INPUT_CONTAINER")
        
        # Azure Search settings
        self.search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
        self.search_key = os.getenv("AZURE_SEARCH_KEY")
        self.index_name = index_name
        
        # Azure OpenAI settings
        self.openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.openai_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.embedding_deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002")
        self.openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")
        
        if not all([self.blob_conn_str, self.container_name, self.search_endpoint, 
                    self.search_key, self.openai_endpoint, self.openai_key]):
            raise ValueError("Missing required environment variables")
        
        # Initialize clients
        self.blob_service = BlobServiceClient.from_connection_string(self.blob_conn_str)
        self.container = self.blob_service.get_container_client(self.container_name)
        
        self.search_client = SearchClient(
            endpoint=self.search_endpoint,
            index_name=self.index_name,
            credential=AzureKeyCredential(self.search_key)
        )
        
        self.openai_client = AzureOpenAI(
            api_version=self.openai_api_version,
            azure_endpoint=self.openai_endpoint,
            api_key=self.openai_key
        )
        
        # Initialize tokenizer
        self.encoding = tiktoken.encoding_for_model("gpt-4o")
        
        # Chunking parameters
        self.chunk_size = 1000 
        self.chunk_overlap = 200 
        
        # Rate limiting for embeddings
        self.embedding_semaphore = threading.Semaphore(5)
        self.embedding_delay = 0.1
        
        # Checkpoint directory
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(exist_ok=True)
        
        # Track processed documents
        self.processed_docs_file = self.checkpoint_dir / f"{index_name}_processed.json"
        self.documents_cache_file = self.checkpoint_dir / f"{index_name}_documents.pkl"
        self.failed_docs_file = self.checkpoint_dir / f"{index_name}_failed.json"
        
        # Load previously processed documents
        self.processed_docs = self.load_processed_docs()
        
        # Training-related keywords
        self.training_keywords = {
            'Safety': ['safety', 'hazard', 'risk', 'incident', 'accident', 'emergency', 'ppe', 'protection'],
            'Environmental': ['environment', 'emission', 'waste', 'pollution', 'sustainability', 'conservation'],
            'Compliance': ['compliance', 'regulation', 'standard', 'requirement', 'audit', 'inspection'],
            'Operations': ['operation', 'procedure', 'process', 'maintenance', 'equipment', 'system'],
            'Leadership': ['leadership', 'management', 'supervision', 'communication', 'teamwork'],
            'Technical': ['technical', 'engineering', 'technology', 'specification', 'design']
        }
    
    # ... (keep all the existing helper methods: load_processed_docs, save_processed_docs, etc.)
    def load_processed_docs(self) -> set:
        """Load set of processed document IDs"""
        if self.processed_docs_file.exists():
            with open(self.processed_docs_file, 'r') as f:
                return set(json.load(f))
        return set()
    
    def save_processed_docs(self):
        """Save processed document IDs"""
        with open(self.processed_docs_file, 'w') as f:
            json.dump(list(self.processed_docs), f)
    
    def save_documents_cache(self, documents: List[Dict[str, Any]]):
        """Save documents to cache file"""
        with open(self.documents_cache_file, 'wb') as f:
            pickle.dump(documents, f)
        logger.info(f"Saved {len(documents)} documents to cache")
    
    def load_documents_cache(self) -> List[Dict[str, Any]]:
        """Load documents from cache file"""
        if self.documents_cache_file.exists():
            with open(self.documents_cache_file, 'rb') as f:
                documents = pickle.load(f)
            logger.info(f"Loaded {len(documents)} documents from cache")
            return documents
        return []
    
    def save_failed_docs(self, failed_docs: List[Dict[str, Any]]):
        """Save failed documents for debugging"""
        existing_failed = []
        if self.failed_docs_file.exists():
            with open(self.failed_docs_file, 'r') as f:
                existing_failed = json.load(f)
        
        existing_failed.extend(failed_docs)
        
        with open(self.failed_docs_file, 'w') as f:
            json.dump(existing_failed, f, indent=2)
    
    def extract_keywords(self, text: str) -> List[str]:
        """Extract training-related keywords from text"""
        keywords = []
        text_lower = text.lower()
        
        for category, terms in self.training_keywords.items():
            if any(term in text_lower for term in terms):
                keywords.append(category)
        
        return keywords
    
    def generate_embedding(self, text: str, max_retries: int = 3) -> Optional[List[float]]:
        """Generate embedding for text with retry logic"""
        with self.embedding_semaphore:
            for attempt in range(max_retries):
                try:
                    # Truncate text if too long
                    tokens = self.encoding.encode(text)
                    if len(tokens) > 8191:
                        text = self.encoding.decode(tokens[:8191])
                    
                    response = self.openai_client.embeddings.create(
                        input=text,
                        model=self.embedding_deployment
                    )
                    
                    # Rate limiting
                    time.sleep(self.embedding_delay)
                    
                    return response.data[0].embedding
                    
                except Exception as e:
                    logger.warning(f"Embedding generation attempt {attempt + 1} failed: {e}")
                    if attempt < max_retries - 1:
                        time.sleep(2 ** attempt)
                    else:
                        logger.error(f"Failed to generate embedding after {max_retries} attempts")
                        return None
    
    def chunk_text(self, text: str) -> List[Dict[str, Any]]:
        """Chunk text into overlapping segments"""
        if not text:
            return []
            
        tokens = self.encoding.encode(text)
        
        if len(tokens) <= self.chunk_size:
            return [{
                'text': text,
                'chunk_index': 0,
                'total_chunks': 1,
                'start_token': 0,
                'end_token': len(tokens)
            }]
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(tokens):
            end = min(start + self.chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self.encoding.decode(chunk_tokens)
            
            chunks.append({
                'text': chunk_text,
                'chunk_index': chunk_index,
                'total_chunks': -1,
                'start_token': start,
                'end_token': end
            })
            
            start = end - self.chunk_overlap if end < len(tokens) else end
            chunk_index += 1
        
        # Update total chunks
        total_chunks = len(chunks)
        for chunk in chunks:
            chunk['total_chunks'] = total_chunks
        
        return chunks
    
    def generate_document_id(self, package_id: str, file_path: str, 
                           chunk_index: Optional[int] = None) -> str:
        """Generate a unique document ID"""
        base_string = f"{package_id}:{file_path}"
        if chunk_index is not None:
            base_string += f":{chunk_index}"
        return hashlib.md5(base_string.encode()).hexdigest()
    
    def create_search_document(self, chunk: ContentChunk) -> Dict[str, Any]:
        """Create a document for Azure Search"""
        doc = {
            "@search.action": "upload",
            "id": chunk.id,
            "packageId": chunk.package_id,
            "packageTitle": chunk.package_title,
            "filePath": chunk.file_path,
            "fileName": os.path.basename(chunk.file_path),
            "contentType": chunk.content_type,
            "fileExtension": os.path.splitext(chunk.file_path)[1].lower(),
            "content": chunk.content,
            "chunkIndex": chunk.chunk_index,
            "totalChunks": chunk.metadata.get("total_chunks", 1),
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps(chunk.metadata)
        }
        
        # Add optional fields from metadata
        if "title" in chunk.metadata:
            doc["title"] = chunk.metadata["title"]
        if "description" in chunk.metadata:
            doc["description"] = chunk.metadata["description"]
        if "language" in chunk.metadata:
            doc["language"] = chunk.metadata["language"]
        if "duration" in chunk.metadata:
            doc["duration"] = float(chunk.metadata["duration"])
        if "page_number" in chunk.metadata:
            doc["pageNumber"] = chunk.metadata["page_number"]
        if "total_pages" in chunk.metadata:
            doc["totalPages"] = chunk.metadata["total_pages"]
        
        # Add collections
        if "keywords" in chunk.metadata:
            doc["keywords"] = chunk.metadata["keywords"]
        if "topics" in chunk.metadata:
            doc["topics"] = chunk.metadata["topics"]
        if "tags" in chunk.metadata:
            doc["tags"] = chunk.metadata["tags"]
        if "authors" in chunk.metadata:
            doc["authors"] = chunk.metadata["authors"]
        
        # Extract training keywords
        training_keywords = self.extract_keywords(chunk.content)
        if training_keywords:
            doc["topics"] = doc.get("topics", []) + training_keywords
        
        # Add embeddings
        if chunk.embedding:
            doc["contentVector"] = chunk.embedding
        
        # Generate title embedding if we have a title
        if "title" in doc and doc["title"]:
            title_embedding = self.generate_embedding(doc["title"])
            if title_embedding:
                doc["titleVector"] = title_embedding
        
        return doc
    
    # ... (keep all existing processing methods)
    def process_text_extract(self, package_id: str, package_title: str, 
                           text_data: Dict[str, str]) -> List[ContentChunk]:
        """Process text file extracts"""
        chunks = []
        
        for file_path, content in text_data.items():
            if not content or file_path in self.processed_docs:
                continue
            
            text_chunks = self.chunk_text(content)
            
            for chunk_info in text_chunks:
                chunk_id = self.generate_document_id(package_id, file_path, chunk_info['chunk_index'])
                
                chunk = ContentChunk(
                    id=chunk_id,
                    package_id=package_id,
                    package_title=package_title,
                    file_path=file_path,
                    content_type="text",
                    chunk_index=chunk_info['chunk_index'],
                    content=chunk_info['text'],
                    metadata={
                        "source_file": file_path,
                        "total_chunks": chunk_info['total_chunks']
                    }
                )
                chunks.append(chunk)
        
        return chunks
    
    def process_pdf_extract(self, package_id: str, package_title: str,
                        pdf_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process PDF extracts from _all_pdf_text.json files"""
        chunks = []
        
        # The pdf_data from _all_pdf_text.json is a simple dict of {file_path: text_content}
        for pdf_path, text_content in pdf_data.items():
            if pdf_path in self.processed_docs:
                continue
            
            if not text_content or not isinstance(text_content, str):
                logger.warning(f"No text content found for PDF: {pdf_path}")
                continue
            
            # Log for debugging
            logger.info(f"    Processing PDF: {pdf_path} ({len(text_content)} chars)")
            
            # Chunk the text
            text_chunks = self.chunk_text(text_content)
            
            for chunk_info in text_chunks:
                chunk_id = self.generate_document_id(package_id, pdf_path, chunk_info['chunk_index'])
                
                metadata = {
                    "source_file": pdf_path,
                    "total_chunks": chunk_info['total_chunks'],
                    "chunk_index": chunk_info['chunk_index'],
                    "title": os.path.basename(pdf_path).replace('.pdf', ''),
                    "file_type": "pdf"
                }
                
                chunk = ContentChunk(
                    id=chunk_id,
                    package_id=package_id,
                    package_title=package_title,
                    file_path=pdf_path,
                    content_type="pdf",
                    chunk_index=chunk_info['chunk_index'],
                    content=chunk_info['text'],
                    metadata=metadata
                )
                chunks.append(chunk)
        
        logger.info(f"    Created {len(chunks)} chunks from {len(pdf_data)} PDF files")
        return chunks
    
    def process_image_descriptions(self, package_id: str, package_title: str,
                                 image_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process image descriptions"""
        chunks = []
        
        for image_path, image_info in image_data.get("images", {}).items():
            if image_path in self.processed_docs:
                continue
                
            description = image_info.get("description", "")
            captions = image_info.get("captions", [])
            tags = image_info.get("tags", [])
            
            # Combine all text content
            combined_text = description
            if captions:
                combined_text += " " + " ".join([c.get("text", "") for c in captions])
            if tags:
                combined_text += " Tags: " + ", ".join([t.get("name", "") for t in tags])
            
            if not combined_text.strip():
                continue
            
            chunk_id = self.generate_document_id(package_id, image_path)
            
            chunk = ContentChunk(
                id=chunk_id,
                package_id=package_id,
                package_title=package_title,
                file_path=image_path,
                content_type="image",
                chunk_index=0,
                content=combined_text,
                metadata={
                    "source_file": image_path,
                    "imageWidth": image_info.get("metadata", {}).get("width", 0),
                    "imageHeight": image_info.get("metadata", {}).get("height", 0),
                    "imageFormat": image_info.get("metadata", {}).get("format", ""),
                    "tags": [t.get("name", "") for t in tags]
                }
            )
            chunks.append(chunk)
        
        return chunks
    
    def generate_embeddings_batch(self, chunks: List[ContentChunk]) -> List[ContentChunk]:
        """Generate embeddings for a batch of chunks"""
        for chunk in chunks:
            if chunk.content:
                chunk.embedding = self.generate_embedding(chunk.content)
        return chunks
    
    def index_documents_batch(self, documents: List[Dict[str, Any]]) -> Dict[str, int]:
        """Index a batch of documents"""
        results = {'succeeded': 0, 'failed': 0}
        failed_docs = []
        
        try:
            # Upload documents
            upload_results = self.search_client.upload_documents(documents=documents)
            
            # Count results
            for i, result in enumerate(upload_results):
                if result.succeeded:
                    results['succeeded'] += 1
                    self.processed_docs.add(documents[i]['id'])
                else:
                    results['failed'] += 1
                    failed_docs.append({
                        'document_id': result.key,
                        'error': str(result.error_message),
                        'document': documents[i]
                    })
                    logger.error(f"Failed to index document {result.key}: {result.error_message}")
            
            # Save progress
            self.save_processed_docs()
            
            # Save failed documents
            if failed_docs:
                self.save_failed_docs(failed_docs)
            
        except Exception as e:
            logger.error(f"Error uploading batch: {e}")
            results['failed'] += len(documents)
        
        return results
    
    def process_package(self, package_id: str, package_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process all extracts for a single package"""
        all_chunks = []
        
        # Get package title from manifest
        package_title = ""
        if package_data.get("manifest"):
            package_title = package_data["manifest"].get("title", package_id)
        
        # Only process text, PDF, and image extracts in main indexer
        # Audio and video will be handled separately
        extract_types = [
            ("text", self.process_text_extract),
            ("pdf", self.process_pdf_extract),
            ("image", self.process_image_descriptions)
        ]
        
        for extract_type, processor in extract_types:
            if package_data.get("content_extracts", {}).get(extract_type):
                try:
                    blob_name = package_data["content_extracts"][extract_type]
                    logger.info(f"  Processing {extract_type} extracts from {blob_name}...")
                    
                    # Download and parse the extract data
                    extract_data = json.loads(
                        self.container.get_blob_client(blob_name).download_blob().readall()
                    )
                    
                    # Process with appropriate method
                    chunks = processor(package_id, package_title, extract_data)
                    
                    if chunks:
                        all_chunks.extend(chunks)
                        logger.info(f"  ✓ Processed {len(chunks)} {extract_type} chunks")
                    else:
                        logger.info(f"  - No new {extract_type} chunks to process (already indexed or no content)")
                        
                except Exception as e:
                    logger.error(f"  ✗ Error processing {extract_type} extracts: {e}")
        
        return all_chunks
        
    def index_all_packages(self, batch_size: int = 100, use_cache: bool = True):
        """Index all packages from the master manifest (excluding multimedia)"""
        logger.info("🚀 Starting SCORM content indexing (text, PDF, images)...")
        logger.info("📽️ Audio and video content should be indexed separately")
        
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
        total_packages = len(packages)
        logger.info(f"Found {total_packages} packages to process")
        
        all_chunks = []
        
        # Process each package with progress
        logger.info("\n" + "="*60)
        logger.info("PHASE 1: Processing packages and extracting content")
        logger.info("="*60)
        
        with tqdm(total=total_packages, desc="Processing packages") as pbar:
            for package_id, package_data in packages.items():
                pbar.set_description(f"Processing {package_id}")
                
                try:
                    chunks = self.process_package(package_id, package_data)
                    
                    if chunks:
                        all_chunks.extend(chunks)
                        pbar.set_postfix({"chunks": len(all_chunks)})
                    
                    pbar.update(1)
                    
                except Exception as e:
                    logger.error(f"Error processing package {package_id}: {e}")
                    pbar.update(1)
        
        logger.info(f"\nTotal chunks extracted: {len(all_chunks)}")
        
        if all_chunks:
            # Generate embeddings with progress
            logger.info("\n" + "="*60)
            logger.info("PHASE 2: Generating embeddings")
            logger.info("="*60)
            
            with tqdm(total=len(all_chunks), desc="Generating embeddings") as pbar:
                for i in range(0, len(all_chunks), 10):  # Process in small batches
                    batch = all_chunks[i:i+10]
                    self.generate_embeddings_batch(batch)
                    pbar.update(len(batch))
            
            # Convert chunks to documents
            logger.info("\nConverting chunks to search documents...")
            all_documents = []
            for chunk in all_chunks:
                doc = self.create_search_document(chunk)
                all_documents.append(doc)
            
            # Index documents in batches
            logger.info(f"\n" + "="*60)
            logger.info(f"PHASE 3: Indexing {len(all_documents)} documents")
            logger.info("="*60)
            
            total_succeeded = 0
            total_failed = 0
            
            # Create batches
            batches = [all_documents[i:i + batch_size] for i in range(0, len(all_documents), batch_size)]
            
            # Process batches with progress bar
            with tqdm(total=len(all_documents), desc="Indexing documents") as pbar:
                for batch_num, batch in enumerate(batches):
                    pbar.set_description(f"Indexing batch {batch_num + 1}/{len(batches)}")
                    
                    results = self.index_documents_batch(batch)
                    total_succeeded += results['succeeded']
                    total_failed += results['failed']
                    
                    pbar.update(len(batch))
                    pbar.set_postfix({
                        "succeeded": total_succeeded, 
                        "failed": total_failed
                    })
                    
                    # Rate limiting
                    time.sleep(0.5)
                
            logger.info(f"\n✅ Indexing complete!")
            logger.info(f"  - Documents indexed: {total_succeeded}")
            logger.info(f"  - Failed documents: {total_failed}")
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        else:
            logger.warning("No documents to index!")
    
    def clear_cache(self):
        """Clear all cache files"""
        logger.info("Clearing cache files...")
        
        files_to_remove = [
            self.processed_docs_file,
            self.documents_cache_file,
            self.failed_docs_file
        ]
        
        for file_path in files_to_remove:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Removed: {file_path}")
        
        self.processed_docs = set()
        logger.info("Cache cleared successfully")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index SCORM content to Azure AI Search')
    parser.add_argument('--batch-size', type=int, default=100,
                       help='Batch size for indexing')
    parser.add_argument('--clear-cache', action='store_true',
                       help='Clear cache and start fresh')
    
    args = parser.parse_args()
    
    try:
        indexer = ScormContentIndexer()
        
        if args.clear_cache:
            indexer.clear_cache()
        
        indexer.index_all_packages(batch_size=args.batch_size)
        
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()