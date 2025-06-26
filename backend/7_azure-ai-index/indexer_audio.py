import json
import os
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
from tqdm import tqdm
import logging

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

class AudioIndexer:
    """Dedicated indexer for SCORM audio transcriptions"""
    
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
        
        logger.info(f"🔧 Initializing AudioIndexer with:")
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
    
    def find_audio_files(self) -> Dict[str, List[str]]:
        """Find all audio-related files in the container"""
        audio_files = {
            "processing_reports": [],      # audio_processing_report_*.json
            "transcription_texts": [],     # *_audio_transcriptions_text.json  
            "all_transcriptions": [],      # *_all_audio_transcriptions.json
            "transcription_summaries": []  # *_audio_transcriptions_summary.json
        }
        
        logger.info("🔍 Searching for audio files...")
        
        blob_count = 0
        for blob in self.container.list_blobs():
            blob_count += 1
            blob_name = blob.name
            
            # Processing reports
            if "audio_processing_report" in blob_name and blob_name.endswith(".json"):
                audio_files["processing_reports"].append(blob_name)
                logger.info(f"📊 Found processing report: {blob_name}")
            
            # Transcription text files (combined_text format)
            elif blob_name.endswith("_audio_transcriptions_text.json"):
                audio_files["transcription_texts"].append(blob_name)
                logger.info(f"📝 Found transcription text: {blob_name}")
            
            # All transcriptions files (individual audio_files format)
            elif blob_name.endswith("_all_audio_transcriptions.json"):
                audio_files["all_transcriptions"].append(blob_name)
                logger.info(f"🎵 Found all transcriptions: {blob_name}")
            
            # Summary files
            elif blob_name.endswith("_audio_transcriptions_summary.json"):
                audio_files["transcription_summaries"].append(blob_name)
                logger.info(f"📋 Found summary: {blob_name}")
        
        logger.info(f"📊 Scanned {blob_count} blobs total")
        for file_type, files in audio_files.items():
            logger.info(f"  - {file_type}: {len(files)} files")
        
        return audio_files
    
    def extract_package_id_from_filename(self, filename: str) -> str:
        """Extract package ID from filename"""
        # Remove path and extension
        basename = os.path.basename(filename)
        
        # Remove common suffixes
        suffixes_to_remove = [
            "_audio_transcriptions_text.json",
            "_all_audio_transcriptions.json", 
            "_audio_transcriptions_summary.json",
            "_audio_processing_report_latest.json",
            "_audio_processing_report.json"
        ]
        
        package_id = basename
        for suffix in suffixes_to_remove:
            if package_id.endswith(suffix):
                package_id = package_id[:-len(suffix)]
                break
        
        return package_id
    
    def process_combined_text_format(self, package_id: str, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process audio transcriptions in combined_text format"""
        documents = []
        
        combined_text = data.get("combined_text", "")
        if not combined_text:
            logger.warning(f"  ⚠️ No combined_text found for {package_id}")
            return documents
        
        logger.info(f"  📝 Processing combined text ({len(combined_text)} characters)")
        
        # Split by audio file sections
        # Pattern: === AUDIO FILE: filepath ===
        sections = re.split(r'=== AUDIO FILE: (.+?) ===', combined_text)
        
        # sections[0] is text before first file (usually empty)
        # sections[1] is first filepath, sections[2] is first content
        # sections[3] is second filepath, sections[4] is second content, etc.
        
        for i in range(1, len(sections), 2):
            if i + 1 < len(sections):
                file_path = sections[i].strip()
                content = sections[i + 1].strip()
                
                # Skip empty content
                if not content or content.lower() in ["no transcript available", "transcript:", ""]:
                    continue
                
                # Clean up content
                if content.startswith("TRANSCRIPT:"):
                    content = content[11:].strip()
                
                logger.info(f"    🎵 Processing {file_path} ({len(content)} chars)")
                
                # Chunk the content
                chunks = self.chunk_text(content)
                
                for chunk_info in chunks:
                    doc = self.create_audio_document(
                        package_id=package_id,
                        file_path=file_path,
                        content=chunk_info["text"],
                        chunk_index=chunk_info["chunk_index"],
                        total_chunks=chunk_info["total_chunks"],
                        extraction_date=data.get("extraction_date", "")
                    )
                    
                    if doc:
                        documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} documents from combined text")
        return documents
    
    def process_individual_files_format(self, package_id: str, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process audio transcriptions in individual audio_files format"""
        documents = []
        
        audio_files = data.get("audio_files", {})
        if not audio_files:
            logger.warning(f"  ⚠️ No audio_files found for {package_id}")
            return documents
        
        logger.info(f"  🎵 Processing {len(audio_files)} individual audio files")
        
        for file_path, file_info in audio_files.items():
            # This format typically just has metadata like sas_url
            # The actual transcription might be in other fields
            
            transcription_text = ""
            
            # Check various possible fields for transcription text
            if isinstance(file_info, dict):
                transcription_text = (
                    file_info.get("transcription", "") or
                    file_info.get("transcript", "") or
                    file_info.get("text", "") or
                    ""
                )
            
            # If we found text content, process it
            if transcription_text and len(transcription_text.strip()) > 10:
                logger.info(f"    📝 Processing {file_path} ({len(transcription_text)} chars)")
                
                chunks = self.chunk_text(transcription_text)
                
                for chunk_info in chunks:
                    doc = self.create_audio_document(
                        package_id=package_id,
                        file_path=file_path,
                        content=chunk_info["text"],
                        chunk_index=chunk_info["chunk_index"], 
                        total_chunks=chunk_info["total_chunks"],
                        extraction_date=data.get("extraction_date", "")
                    )
                    
                    if doc:
                        documents.append(doc)
            else:
                logger.debug(f"    ⚠️ No transcription text found for {file_path}")
        
        logger.info(f"  ✅ Created {len(documents)} documents from individual files")
        return documents
    
    def create_audio_document(self, 
                            package_id: str,
                            file_path: str, 
                            content: str,
                            chunk_index: int,
                            total_chunks: int,
                            extraction_date: str = "") -> Optional[Dict[str, Any]]:
        """Create a search document for audio content"""
        
        if not content or len(content.strip()) < 10:
            return None
        
        # Generate unique ID
        doc_id = f"{package_id}_{file_path}_{chunk_index}".replace("/", "_").replace("\\", "_")
        doc_id = re.sub(r'[^a-zA-Z0-9_-]', '_', doc_id)
        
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
            "contentType": "audio",
            "fileExtension": ".mp3",
            "content": self.safe_string(content, max_length=32000),  # Azure Search limit
            "chunkIndex": chunk_index,
            "totalChunks": total_chunks,
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps({
                "extraction_date": extraction_date,
                "media_type": "transcription",
                "source_file": file_path
            })
        }
        
        # Add embedding if available
        if embedding:
            doc["contentVector"] = embedding
        
        return doc
    
    def index_audio_content(self):
        """Index all audio content"""
        logger.info("🎵 Starting audio content indexing...")
        
        # Find all audio files
        audio_files = self.find_audio_files()
        
        if not any(audio_files.values()):
            logger.error("❌ No audio files found!")
            return None
        
        all_documents = []
        
        # Process transcription text files (combined_text format)
        for text_file in audio_files["transcription_texts"]:
            logger.info(f"📝 Processing transcription text file: {text_file}")
            
            try:
                # Load data
                data = json.loads(
                    self.container.get_blob_client(text_file).download_blob().readall()
                )
                
                package_id = self.extract_package_id_from_filename(text_file)
                logger.info(f"  📦 Package ID: {package_id}")
                
                # Process combined text format
                docs = self.process_combined_text_format(package_id, data)
                all_documents.extend(docs)
                
            except Exception as e:
                logger.error(f"❌ Error processing {text_file}: {e}")
        
        # Process individual transcription files
        for transcription_file in audio_files["all_transcriptions"]:
            logger.info(f"🎵 Processing all transcriptions file: {transcription_file}")
            
            try:
                # Load data
                data = json.loads(
                    self.container.get_blob_client(transcription_file).download_blob().readall()
                )
                
                package_id = self.extract_package_id_from_filename(transcription_file)
                logger.info(f"  📦 Package ID: {package_id}")
                
                # Process individual files format
                docs = self.process_individual_files_format(package_id, data)
                all_documents.extend(docs)
                
            except Exception as e:
                logger.error(f"❌ Error processing {transcription_file}: {e}")
        
        if not all_documents:
            logger.warning("⚠️ No audio documents found to index!")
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
        
        with tqdm(total=len(all_documents), desc="Indexing audio") as pbar:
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
        logger.info(f"\n🎵 Audio indexing complete!")
        logger.info(f"  - Documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        if len(all_documents) > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        # Save indexing report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_audio_documents": len(all_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "success_rate": total_succeeded / len(all_documents) * 100 if all_documents else 0,
            "index_name": self.index_name,
            "files_processed": {
                "transcription_texts": len(audio_files["transcription_texts"]),
                "all_transcriptions": len(audio_files["all_transcriptions"]),
                "processing_reports": len(audio_files["processing_reports"]),
                "summaries": len(audio_files["transcription_summaries"])
            }
        }
        
        # Save report to blob storage
        report_blob_name = f"indexing_reports/audio_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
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
    """Main function to run audio indexing"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index audio content to Azure AI Search')
    parser.add_argument('--index-name', type=str, default="SCORMScopeAI-scorm-content",
                       help='Name of the search index')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Create indexer using environment variables
        indexer = AudioIndexer(index_name=args.index_name)
        
        # Run indexing
        result = indexer.index_audio_content()
        
        if result:
            logger.info("🎉 Audio indexing completed successfully!")
        else:
            logger.error("💥 Audio indexing failed!")
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()