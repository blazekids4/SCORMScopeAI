import os
import json
import hashlib
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
import time
import threading
import tiktoken

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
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

class VideoTranscriptIndexer:
    def __init__(self, index_name: str = "SCORMScopeAI-scorm-content"):
        """Initialize the video transcript indexer"""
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
    
    def safe_string(self, value: Any, default: str = "") -> str:
        """Ensure a value is a non-null string"""
        if value is None:
            return default
        return str(value).strip() if str(value).strip() else default
    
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
                           chunk_index: Optional[int] = None, content_type: str = "") -> str:
        """Generate a unique document ID"""
        base_string = f"{content_type}:{package_id}:{file_path}"
        if chunk_index is not None:
            base_string += f":{chunk_index}"
        return hashlib.md5(base_string.encode()).hexdigest()
    
    def create_video_document(self, package_id: str, file_path: str, content: str,
                             chunk_index: int, total_chunks: int, 
                             metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Create a search document for video content"""
        
        doc_id = self.generate_document_id(package_id, file_path, chunk_index, "video")
        
        # Generate embedding
        embedding = self.generate_embedding(content)
        
        # Use safe string methods to prevent null values
        safe_package_id = self.safe_string(package_id, "unknown")
        safe_file_path = self.safe_string(file_path, "unknown")
        safe_content = self.safe_string(content, "")
        
        doc = {
            "@search.action": "upload",
            "id": doc_id,
            "packageId": safe_package_id,
            "packageTitle": safe_package_id,  # Use package ID as title
            "filePath": safe_file_path,
            "fileName": self.safe_string(os.path.basename(safe_file_path), "unknown"),
            "contentType": "video",
            "fileExtension": self.safe_string(os.path.splitext(safe_file_path)[1].lower(), ""),
            "content": safe_content,
            "chunkIndex": chunk_index,
            "totalChunks": total_chunks,
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps(metadata) if metadata else "{}"
        }
        
        # Add optional fields with safe handling
        if metadata.get("duration"):
            try:
                doc["duration"] = float(metadata["duration"])
            except (ValueError, TypeError):
                pass  # Don't include duration if invalid
        
        # Handle language safely
        language = self.safe_string(metadata.get("language", ""))
        if language:
            doc["language"] = language
        
        # Add embedding
        if embedding:
            doc["contentVector"] = embedding
        
        return doc
    
    def find_video_transcript_files(self) -> List[str]:
        """Find all video transcript JSON files"""
        transcript_files = []
        
        logger.info("🔍 Searching for video transcript files...")
        
        blob_count = 0
        for blob in self.container.list_blobs():
            blob_count += 1
            blob_name = blob.name
            
            # Look for video transcript files
            if ("video_transcripts.json" in blob_name or 
                "video_insights_summary.json" in blob_name) and blob_name.startswith("scorm-output/"):
                transcript_files.append(blob_name)
                logger.info(f"📺 Found video file: {blob_name}")
        
        logger.info(f"📊 Scanned {blob_count} blobs total")
        logger.info(f"📊 Found {len(transcript_files)} video transcript/insight files")
        return transcript_files
    
    def process_video_transcripts_file(self, transcript_file_path: str) -> List[Dict[str, Any]]:
        """Process a single video transcript/insight file"""
        documents = []
        
        # Extract package name from path
        package_name = transcript_file_path.split("/")[1] if "/" in transcript_file_path else "unknown"
        
        logger.info(f"  📺 Processing {transcript_file_path} for package {package_name}")
        
        try:
            # Load the transcript file
            transcript_data = json.loads(
                self.container.get_blob_client(transcript_file_path).download_blob().readall()
            )
            
            # Handle different file formats
            if "transcripts" in transcript_data:
                # Format: {"transcripts": {filepath: "transcript text"}}
                transcripts = transcript_data["transcripts"]
                logger.info(f"    📝 Found transcripts format with {len(transcripts)} videos")
                
                for video_file, transcript_text in transcripts.items():
                    transcript = self.safe_string(transcript_text)
                    
                    if not transcript:
                        logger.warning(f"      ⚠️ No transcript text for {video_file}")
                        continue
                    
                    logger.info(f"      📝 Processing {video_file}: {len(transcript)} characters")
                    
                    # Chunk the transcript
                    text_chunks = self.chunk_text(transcript)
                    
                    for chunk_info in text_chunks:
                        metadata = {
                            "source_file": self.safe_string(video_file),
                            "total_chunks": chunk_info['total_chunks'],
                            "file_type": "video_transcript"
                        }
                        
                        doc = self.create_video_document(
                            package_id=package_name,
                            file_path=self.safe_string(video_file),
                            content=chunk_info['text'],
                            chunk_index=chunk_info['chunk_index'],
                            total_chunks=chunk_info['total_chunks'],
                            metadata=metadata
                        )
                        
                        documents.append(doc)
            
            elif "videos" in transcript_data:
                # Format: {"videos": {filepath: {transcript: "...", duration: ..., etc}}}
                videos = transcript_data["videos"]
                logger.info(f"    🎬 Found videos format with {len(videos)} videos")
                
                for video_file, video_info in videos.items():
                    transcript = self.safe_string(video_info.get("transcript", ""))
                    
                    if not transcript:
                        logger.warning(f"      ⚠️ No transcript for {video_file}")
                        continue
                    
                    logger.info(f"      📝 Processing {video_file}: {len(transcript)} characters")
                    
                    # Chunk the transcript
                    text_chunks = self.chunk_text(transcript)
                    
                    for chunk_info in text_chunks:
                        metadata = {
                            "source_file": self.safe_string(video_file),
                            "total_chunks": chunk_info['total_chunks'],
                            "duration": video_info.get("duration", 0),
                            "language": self.safe_string(video_info.get("language", "")),
                            "videoId": self.safe_string(video_info.get("video_id", "")),
                            "file_type": "video_insights"
                        }
                        
                        doc = self.create_video_document(
                            package_id=package_name,
                            file_path=self.safe_string(video_file),
                            content=chunk_info['text'],
                            chunk_index=chunk_info['chunk_index'],
                            total_chunks=chunk_info['total_chunks'],
                            metadata=metadata
                        )
                        
                        documents.append(doc)
            
            else:
                logger.warning(f"    ⚠️ Unknown format in {transcript_file_path}")
            
        except Exception as e:
            logger.error(f"    ❌ Error processing {transcript_file_path}: {e}")
        
        logger.info(f"    ✅ Created {len(documents)} documents from {transcript_file_path}")
        return documents
    
    def index_all_video_transcripts(self):
        """Index ALL video transcript files directly"""
        logger.info("🎬 Starting direct video transcript indexing...")
        
        # Find all video transcript files
        transcript_files = self.find_video_transcript_files()
        
        if not transcript_files:
            logger.error("❌ No video transcript files found!")
            return
        
        all_documents = []
        
        # Process each transcript file
        for transcript_file in transcript_files:
            docs = self.process_video_transcripts_file(transcript_file)
            all_documents.extend(docs)
        
        if not all_documents:
            logger.warning("⚠️ No video documents found to index!")
            return
        
        # Index documents in batches
        logger.info(f"🚀 Indexing {len(all_documents)} video documents...")
        
        batch_size = 10
        total_succeeded = 0
        total_failed = 0
        
        # Create batches
        batches = [all_documents[i:i + batch_size] for i in range(0, len(all_documents), batch_size)]
        
        # Process batches with progress bar
        with tqdm(total=len(all_documents), desc="Indexing videos") as pbar:
            for batch_num, batch in enumerate(batches):
                pbar.set_description(f"Indexing batch {batch_num + 1}/{len(batches)}")
                
                try:
                    # Upload documents
                    upload_results = self.search_client.upload_documents(documents=batch)
                    
                    # Count results
                    batch_succeeded = 0
                    batch_failed = 0
                    
                    for result in upload_results:
                        if result.succeeded:
                            batch_succeeded += 1
                        else:
                            batch_failed += 1
                            logger.error(f"Failed to index {result.key}: {result.error_message}")
                    
                    total_succeeded += batch_succeeded
                    total_failed += batch_failed
                    
                    pbar.update(len(batch))
                    pbar.set_postfix({
                        "succeeded": total_succeeded, 
                        "failed": total_failed
                    })
                    
                    # Rate limiting
                    time.sleep(0.5)
                    
                except Exception as e:
                    logger.error(f"Error uploading batch {batch_num + 1}: {e}")
                    total_failed += len(batch)
                    pbar.update(len(batch))
        
        logger.info(f"\n✅ Video indexing complete!")
        logger.info(f"  - Documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        if len(all_documents) > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        # Save report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_video_documents": len(all_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "index_name": self.index_name,
            "transcript_files_processed": len(transcript_files),
            "files_processed": transcript_files
        }
        
        report_blob_name = f"scorm-output/video_transcript_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        report_client = self.container.get_blob_client(report_blob_name)
        report_client.upload_blob(json.dumps(report, indent=2), overwrite=True)
        
        logger.info(f"📊 Report saved to: {report_blob_name}")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index video transcripts to Azure AI Search')
    parser.add_argument('--index-name', type=str, default="SCORMScopeAI-scorm-content",
                       help='Name of the search index')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        indexer = VideoTranscriptIndexer(index_name=args.index_name)
        indexer.index_all_video_transcripts()
        
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()