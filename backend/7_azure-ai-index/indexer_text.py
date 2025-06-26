import json
import os
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
from tqdm import tqdm
import logging
import hashlib
import tiktoken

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

class TextIndexer:
    """Dedicated indexer for SCORM text content"""
    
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
        
        logger.info(f"🔧 Initializing TextIndexer with:")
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
        
        # Initialize tokenizer
        self.encoding = tiktoken.encoding_for_model("gpt-4o")
        
        # Chunking parameters
        self.chunk_size = 1000  # tokens
        self.chunk_overlap = 200  # tokens
        
        # Training-related keywords for categorization
        self.training_keywords = {
            'Safety': ['safety', 'hazard', 'risk', 'incident', 'accident', 'emergency', 'ppe', 'protection'],
            'Environmental': ['environment', 'emission', 'waste', 'pollution', 'sustainability', 'conservation'],
            'Compliance': ['compliance', 'regulation', 'standard', 'requirement', 'audit', 'inspection'],
            'Operations': ['operation', 'procedure', 'process', 'maintenance', 'equipment', 'system'],
            'Leadership': ['leadership', 'management', 'supervision', 'communication', 'teamwork'],
            'Technical': ['technical', 'engineering', 'technology', 'specification', 'design']
        }
    
    def safe_string(self, value: Any, max_length: int = 32000) -> str:
        """Safely convert value to string and truncate if needed"""
        if value is None:
            return ""
        
        str_value = str(value).strip()
        if len(str_value) > max_length:
            str_value = str_value[:max_length-3] + "..."
        
        return str_value
    
    def generate_document_id(self, package_id: str, file_path: str, 
                           chunk_index: Optional[int] = None) -> str:
        """Generate a unique document ID for text content"""
        base_string = f"text:{package_id}:{file_path}"
        if chunk_index is not None:
            base_string += f":{chunk_index}"
        return hashlib.md5(base_string.encode()).hexdigest()
    
    def extract_keywords(self, text: str) -> List[str]:
        """Extract training-related keywords from text"""
        keywords = []
        text_lower = text.lower()
        
        for category, terms in self.training_keywords.items():
            if any(term in text_lower for term in terms):
                keywords.append(category)
        
        return list(set(keywords))  # Remove duplicates
    
    def detect_language(self, text: str) -> str:
        """Simple language detection based on common patterns"""
        # Check for French patterns
        french_patterns = [
            r'\b(le|la|les|de|du|des|un|une|et|à|pour|dans|sur|avec|sans|mais|ou|donc|car)\b',
            r'[àâäéèêëïîôùûüÿæœç]'
        ]
        
        french_count = sum(len(re.findall(pattern, text.lower())) for pattern in french_patterns)
        
        # If more than 5% of words appear to be French, classify as French
        word_count = len(text.split())
        if word_count > 0 and french_count / word_count > 0.05:
            return "fr-CA"
        
        return "en-US"
    
    def chunk_text(self, text: str) -> List[Dict[str, Any]]:
        """Chunk text into overlapping segments using token-based chunking"""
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
                'total_chunks': -1,  # Will be updated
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
    
    def get_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding for text"""
        try:
            if not text or len(text.strip()) == 0:
                return None
            
            # Truncate if too long
            tokens = self.encoding.encode(text)
            if len(tokens) > 8191:
                text = self.encoding.decode(tokens[:8191])
                
            response = self.openai_client.embeddings.create(
                input=text,
                model=self.embedding_model
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Error getting embedding: {e}")
            return None
    
    def find_text_files(self) -> Dict[str, List[str]]:
        """Find all text-related JSON files in the container"""
        text_files = {
            "all_text": [],              # *_all_text.json
            "text_extracts": [],         # *_text_extracts.json
            "text_content": []           # *_text_content.json (if exists)
        }
        
        logger.info("🔍 Searching for text extract files...")
        
        blob_count = 0
        for blob in self.container.list_blobs():
            blob_count += 1
            blob_name = blob.name
            
            # All text files (main files to index)
            if blob_name.endswith("_all_text.json"):
                text_files["all_text"].append(blob_name)
                logger.info(f"📄 Found all text: {blob_name}")
            
            # Text extracts
            elif blob_name.endswith("_text_extracts.json"):
                text_files["text_extracts"].append(blob_name)
                logger.info(f"📝 Found text extracts: {blob_name}")
            
            # Text content files (if any)
            elif blob_name.endswith("_text_content.json"):
                text_files["text_content"].append(blob_name)
                logger.info(f"📋 Found text content: {blob_name}")
        
        logger.info(f"📊 Scanned {blob_count} blobs total")
        for file_type, files in text_files.items():
            logger.info(f"  - {file_type}: {len(files)} files")
        
        return text_files
    
    def extract_package_id_from_filename(self, filename: str) -> str:
        """Extract package ID from filename"""
        # Remove path and extension
        basename = os.path.basename(filename)
        
        # Remove common suffixes
        suffixes_to_remove = [
            "_all_text.json",
            "_text_extracts.json",
            "_text_content.json"
        ]
        
        package_id = basename
        for suffix in suffixes_to_remove:
            if package_id.endswith(suffix):
                package_id = package_id[:-len(suffix)]
                break
        
        return package_id
    
    def process_text_files(self, package_id: str, text_data: Dict[str, str], 
                          extraction_date: str = "") -> List[Dict[str, Any]]:
        """Process text files from extracted data"""
        documents = []
        
        if not text_data:
            logger.warning(f"  ⚠️ No text files found for {package_id}")
            return documents
        
        logger.info(f"  📄 Processing {len(text_data)} text files")
        
        for file_path, content in text_data.items():
            if not content or len(content.strip()) < 10:
                logger.debug(f"    ⚠️ Skipping {file_path} - no significant content")
                continue
            
            logger.info(f"    📄 Processing {file_path} ({len(content)} chars)")
            
            # Detect language
            language = self.detect_language(content)
            
            # Extract keywords
            keywords = self.extract_keywords(content)
            
            # Extract title from file path or content
            title = os.path.basename(file_path).replace('_', ' ').replace('-', ' ')
            if title.endswith('.txt'):
                title = title[:-4]
            if title.endswith('.html'):
                title = title[:-5]
            
            # Create metadata
            metadata = {
                "source_file": file_path,
                "language": language,
                "topics": keywords,
                "file_type": "text",
                "extraction_date": extraction_date
            }
            
            # Chunk the content
            chunks = self.chunk_text(content)
            
            for chunk_info in chunks:
                doc = self.create_text_document(
                    package_id=package_id,
                    file_path=file_path,
                    content=chunk_info["text"],
                    chunk_index=chunk_info["chunk_index"],
                    total_chunks=chunk_info["total_chunks"],
                    title=title,
                    metadata=metadata
                )
                
                if doc:
                    documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} documents from text files")
        return documents
    
    def create_text_document(self, 
                           package_id: str,
                           file_path: str, 
                           content: str,
                           chunk_index: int,
                           total_chunks: int,
                           title: str,
                           metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Create a search document for text content"""
        
        if not content or len(content.strip()) < 10:
            return None
        
        # Generate unique ID
        doc_id = self.generate_document_id(package_id, file_path, chunk_index)
        
        # Get file extension
        file_extension = os.path.splitext(file_path)[1].lower()
        if not file_extension:
            file_extension = ".txt"
        
        # Get embedding
        embedding = self.get_embedding(content)
        
        # Get title embedding
        title_embedding = None
        if title:
            title_embedding = self.get_embedding(title)
        
        # Create document - matching the schema
        doc = {
            "@search.action": "upload",
            "id": doc_id,
            "packageId": self.safe_string(package_id),
            "packageTitle": self.safe_string(package_id.replace("_", " ").title()),
            "filePath": self.safe_string(file_path),
            "fileName": self.safe_string(os.path.basename(file_path)),
            "contentType": "text",
            "fileExtension": file_extension,
            "content": self.safe_string(content, max_length=32000),  # Azure Search limit
            "chunkIndex": chunk_index,
            "totalChunks": total_chunks,
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps(metadata),
            "title": self.safe_string(title, max_length=1000),
            "language": metadata.get("language", "en-US")
        }
        
        # Add topics/keywords if available
        if metadata.get("topics"):
            doc["topics"] = metadata["topics"]
        
        # Add embedding if available
        if embedding:
            doc["contentVector"] = embedding
            
        # Add title embedding if available
        if title_embedding:
            doc["titleVector"] = title_embedding
        
        return doc
    
    def index_text_content(self):
        """Index all text content"""
        logger.info("📄 Starting text content indexing...")
        
        # Find all text files
        text_files = self.find_text_files()
        
        # Prioritize _all_text.json files
        files_to_process = text_files["all_text"]
        if not files_to_process:
            files_to_process = text_files["text_extracts"]
        
        if not files_to_process:
            logger.error("❌ No text extract files found!")
            return None
        
        all_documents = []
        packages_processed = set()
        
        # Process text files
        for text_file in files_to_process:
            logger.info(f"📄 Processing text file: {text_file}")
            
            try:
                # Load data
                data = json.loads(
                    self.container.get_blob_client(text_file).download_blob().readall()
                )
                
                package_id = self.extract_package_id_from_filename(text_file)
                logger.info(f"  📦 Package ID: {package_id}")
                packages_processed.add(package_id)
                
                # Get extraction date if available
                extraction_date = ""
                if isinstance(data, dict) and "extraction_date" in data:
                    extraction_date = data["extraction_date"]
                    text_data = data.get("files", data.get("text_files", {}))
                else:
                    # Direct format: {file_path: content}
                    text_data = data
                
                # Process text files
                docs = self.process_text_files(package_id, text_data, extraction_date)
                all_documents.extend(docs)
                
            except Exception as e:
                logger.error(f"❌ Error processing {text_file}: {e}")
        
        if not all_documents:
            logger.warning("⚠️ No text documents found to index!")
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
        
        with tqdm(total=len(all_documents), desc="Indexing text") as pbar:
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
        logger.info(f"\n📄 Text indexing complete!")
        logger.info(f"  - Documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        logger.info(f"  - Packages processed: {len(packages_processed)}")
        if len(all_documents) > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        # Save indexing report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_text_documents": len(all_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "success_rate": total_succeeded / len(all_documents) * 100 if all_documents else 0,
            "index_name": self.index_name,
            "packages_processed": list(packages_processed),
            "files_processed": {
                "all_text": len(text_files["all_text"]),
                "text_extracts": len(text_files["text_extracts"]),
                "text_content": len(text_files["text_content"])
            }
        }
        
        # Save report to blob storage
        report_blob_name = f"indexing_reports/text_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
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
    """Main function to run text indexing"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index text content to Azure AI Search')
    parser.add_argument('--index-name', type=str, default="SCORMScopeAI-scorm-content",
                       help='Name of the search index')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Create indexer using environment variables
        indexer = TextIndexer(index_name=args.index_name)
        
        # Run indexing
        result = indexer.index_text_content()
        
        if result:
            logger.info("🎉 Text indexing completed successfully!")
        else:
            logger.error("💥 Text indexing failed!")
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()