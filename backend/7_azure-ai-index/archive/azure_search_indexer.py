import os
import json
import logging
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from pathlib import Path
import hashlib
from dataclasses import dataclass, asdict
import asyncio
from concurrent.futures import ThreadPoolExecutor
import numpy as np

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SimpleField,
    SearchableField,
    VectorSearch,
    VectorSearchProfile,
    HnswAlgorithmConfiguration,
    VectorSearchAlgorithm,
    SearchField,
    SearchFieldDataType,
    ComplexField,
    SemanticConfiguration,
    SemanticPrioritizedFields,
    SemanticField,
    SemanticSearch
)
from azure.core.credentials import AzureKeyCredential
from openai import AzureOpenAI
import tiktoken

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()

# Azure Storage configuration
BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")

# Azure AI Search configuration
SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
SEARCH_INDEX_NAME = os.getenv("SEARCH_INDEX_NAME", "SCORMScopeAI-scorm-content")

# Azure OpenAI configuration for embeddings
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_KEY = os.getenv("AZURE_OPENAI_KEY")
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

# Chunking configuration
CHUNK_SIZE = 1000 # tokens
CHUNK_OVERLAP = 200  # tokens
EMBEDDING_DIMENSION = 1536  # for text-embedding-ada-002

# Batch configuration
BATCH_SIZE = 100
MAX_WORKERS = 4

# Validate required environment variables
required_vars = {
    "BLOB_CONN_STR": BLOB_CONN_STR,
    "INPUT_CONTAINER": INPUT_CONTAINER,
    "AZURE_SEARCH_ENDPOINT": SEARCH_ENDPOINT,
    "AZURE_SEARCH_KEY": SEARCH_KEY,
    "AZURE_OPENAI_ENDPOINT": AZURE_OPENAI_ENDPOINT,
    "AZURE_OPENAI_KEY": AZURE_OPENAI_KEY
}

missing_vars = [var for var, value in required_vars.items() if not value]
if missing_vars:
    raise RuntimeError(f"Missing required environment variables: {', '.join(missing_vars)}")

# Initialize clients
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)

search_credential = AzureKeyCredential(SEARCH_KEY)
index_client = SearchIndexClient(endpoint=SEARCH_ENDPOINT, credential=search_credential)
search_client = SearchClient(endpoint=SEARCH_ENDPOINT, index_name=SEARCH_INDEX_NAME, credential=search_credential)

openai_client = AzureOpenAI(
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
    api_key=AZURE_OPENAI_KEY,
    api_version=AZURE_OPENAI_API_VERSION
)


@dataclass
class ContentChunk:
    """Represents a chunk of content to be indexed"""
    id: str
    package_id: str
    file_path: str
    content_type: str  # text, pdf, image, audio, video
    chunk_index: int
    content: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None
    
    def to_search_document(self) -> Dict[str, Any]:
        """Convert to Azure Search document format"""
        doc = {
            "id": self.id,
            "packageId": self.package_id,
            "filePath": self.file_path,
            "contentType": self.content_type,
            "chunkIndex": self.chunk_index,
            "content": self.content,
            "metadata": json.dumps(self.metadata),
            "lastUpdated": datetime.utcnow().isoformat()
        }
        
        if self.embedding:
            doc["contentVector"] = self.embedding
            
        # Add searchable metadata fields
        if "title" in self.metadata:
            doc["title"] = self.metadata["title"]
        if "description" in self.metadata:
            doc["description"] = self.metadata["description"]
        if "keywords" in self.metadata:
            doc["keywords"] = " ".join(self.metadata["keywords"]) if isinstance(self.metadata["keywords"], list) else self.metadata["keywords"]
        if "duration" in self.metadata:
            doc["duration"] = float(self.metadata["duration"])
        if "language" in self.metadata:
            doc["language"] = self.metadata["language"]
            
        return doc


class TextChunker:
    """Handles text chunking for embeddings"""
    
    def __init__(self, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.encoding = tiktoken.get_encoding("cl100k_base")
    
    def chunk_text(self, text: str) -> List[str]:
        """Split text into overlapping chunks based on token count"""
        if not text:
            return []
            
        tokens = self.encoding.encode(text)
        chunks = []
        
        start = 0
        while start < len(tokens):
            end = start + self.chunk_size
            chunk_tokens = tokens[start:end]
            chunk_text = self.encoding.decode(chunk_tokens)
            chunks.append(chunk_text)
            
            # Move start position for overlap
            start = end - self.overlap
            if start >= len(tokens):
                break
                
        return chunks


class ContentProcessor:
    """Processes different types of content extracts"""
    
    def __init__(self, chunker: TextChunker):
        self.chunker = chunker
        
    def process_text_extract(self, package_id: str, text_data: Dict[str, str]) -> List[ContentChunk]:
        """Process text file extracts"""
        chunks = []
        
        for file_path, content in text_data.items():
            if not content:
                continue
                
            file_chunks = self.chunker.chunk_text(content)
            
            for idx, chunk_content in enumerate(file_chunks):
                chunk_id = hashlib.md5(f"{package_id}:{file_path}:{idx}".encode()).hexdigest()
                
                chunk = ContentChunk(
                    id=chunk_id,
                    package_id=package_id,
                    file_path=file_path,
                    content_type="text",
                    chunk_index=idx,
                    content=chunk_content,
                    metadata={
                        "source_file": file_path,
                        "total_chunks": len(file_chunks)
                    }
                )
                chunks.append(chunk)
                
        return chunks
    
    def process_pdf_extract(self, package_id: str, pdf_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process PDF extracts"""
        chunks = []
        
        for pdf_path, pdf_info in pdf_data.get("pdfs", {}).items():
            # Process full text
            full_text = pdf_info.get("full_text", "")
            if full_text:
                text_chunks = self.chunker.chunk_text(full_text)
                
                for idx, chunk_content in enumerate(text_chunks):
                    chunk_id = hashlib.md5(f"{package_id}:{pdf_path}:text:{idx}".encode()).hexdigest()
                    
                    metadata = {
                        "source_file": pdf_path,
                        "total_chunks": len(text_chunks),
                        "page_count": pdf_info.get("page_count", 0),
                        "title": pdf_info.get("metadata", {}).get("title", ""),
                        "author": pdf_info.get("metadata", {}).get("author", "")
                    }
                    
                    chunk = ContentChunk(
                        id=chunk_id,
                        package_id=package_id,
                        file_path=pdf_path,
                        content_type="pdf",
                        chunk_index=idx,
                        content=chunk_content,
                        metadata=metadata
                    )
                    chunks.append(chunk)
            
            # Process individual pages if needed
            for page_num, page_text in pdf_info.get("pages", {}).items():
                if not page_text:
                    continue
                    
                page_chunks = self.chunker.chunk_text(page_text)
                
                for idx, chunk_content in enumerate(page_chunks):
                    chunk_id = hashlib.md5(f"{package_id}:{pdf_path}:page{page_num}:{idx}".encode()).hexdigest()
                    
                    chunk = ContentChunk(
                        id=chunk_id,
                        package_id=package_id,
                        file_path=pdf_path,
                        content_type="pdf",
                        chunk_index=idx,
                        content=chunk_content,
                        metadata={
                            "source_file": pdf_path,
                            "page_number": int(page_num),
                            "total_chunks": len(page_chunks)
                        }
                    )
                    chunks.append(chunk)
                    
        return chunks
    
    def process_image_descriptions(self, package_id: str, image_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process image descriptions"""
        chunks = []
        
        for image_path, image_info in image_data.get("images", {}).items():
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
            
            chunk_id = hashlib.md5(f"{package_id}:{image_path}".encode()).hexdigest()
            
            chunk = ContentChunk(
                id=chunk_id,
                package_id=package_id,
                file_path=image_path,
                content_type="image",
                chunk_index=0,
                content=combined_text,
                metadata={
                    "source_file": image_path,
                    "width": image_info.get("metadata", {}).get("width", 0),
                    "height": image_info.get("metadata", {}).get("height", 0),
                    "format": image_info.get("metadata", {}).get("format", ""),
                    "tags": [t.get("name", "") for t in tags],
                    "confidence_scores": {
                        tag.get("name", ""): tag.get("confidence", 0) 
                        for tag in tags
                    }
                }
            )
            chunks.append(chunk)
            
        return chunks
    
    def process_audio_transcriptions(self, package_id: str, audio_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process audio transcriptions"""
        chunks = []
        
        for audio_path, audio_info in audio_data.get("audio_files", {}).items():
            transcription = audio_info.get("transcription", {}).get("text", "")
            
            if not transcription:
                continue
                
            text_chunks = self.chunker.chunk_text(transcription)
            
            for idx, chunk_content in enumerate(text_chunks):
                chunk_id = hashlib.md5(f"{package_id}:{audio_path}:{idx}".encode()).hexdigest()
                
                chunk = ContentChunk(
                    id=chunk_id,
                    package_id=package_id,
                    file_path=audio_path,
                    content_type="audio",
                    chunk_index=idx,
                    content=chunk_content,
                    metadata={
                        "source_file": audio_path,
                        "total_chunks": len(text_chunks),
                        "duration": audio_info.get("duration", 0),
                        "language": audio_info.get("transcription", {}).get("language", "")
                    }
                )
                chunks.append(chunk)
                
        return chunks
    
    def process_video_insights(self, package_id: str, video_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process video insights and transcripts"""
        chunks = []
        
        for video_path, video_info in video_data.get("videos", {}).items():
            insights = video_info.get("insights", {})
            
            # Process transcript
            transcript = insights.get("transcript", "")
            if transcript:
                text_chunks = self.chunker.chunk_text(transcript)
                
                for idx, chunk_content in enumerate(text_chunks):
                    chunk_id = hashlib.md5(f"{package_id}:{video_path}:transcript:{idx}".encode()).hexdigest()
                    
                    metadata = {
                        "source_file": video_path,
                        "total_chunks": len(text_chunks),
                        "duration": insights.get("duration", 0),
                        "language": insights.get("language", ""),
                        "video_id": video_info.get("video_id", "")
                    }
                    
                    # Add keywords and topics
                    if insights.get("keywords"):
                        metadata["keywords"] = [kw.get("name", "") for kw in insights["keywords"][:10]]
                    if insights.get("topics"):
                        metadata["topics"] = [topic.get("name", "") for topic in insights["topics"][:10]]
                    
                    chunk = ContentChunk(
                        id=chunk_id,
                        package_id=package_id,
                        file_path=video_path,
                        content_type="video",
                        chunk_index=idx,
                        content=chunk_content,
                        metadata=metadata
                    )
                    chunks.append(chunk)
            
            # Process OCR text if available
            ocr_texts = insights.get("ocr", [])
            if ocr_texts:
                ocr_content = " ".join(ocr_texts)
                chunk_id = hashlib.md5(f"{package_id}:{video_path}:ocr".encode()).hexdigest()
                
                chunk = ContentChunk(
                    id=chunk_id,
                    package_id=package_id,
                    file_path=video_path,
                    content_type="video",
                    chunk_index=0,
                    content=f"OCR Text: {ocr_content}",
                    metadata={
                        "source_file": video_path,
                        "content_subtype": "ocr",
                        "video_id": video_info.get("video_id", "")
                    }
                )
                chunks.append(chunk)
                
        return chunks


class EmbeddingGenerator:
    """Generates embeddings for content chunks"""
    
    def __init__(self, batch_size: int = 16):
        self.batch_size = batch_size
        
    async def generate_embeddings_batch(self, chunks: List[ContentChunk]) -> List[ContentChunk]:
        """Generate embeddings for a batch of chunks"""
        texts = [chunk.content for chunk in chunks]
        
        try:
            response = openai_client.embeddings.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                input=texts
            )
            
            for i, chunk in enumerate(chunks):
                chunk.embedding = response.data[i].embedding
                
        except Exception as e:
            logger.error(f"Error generating embeddings: {e}")
            # Don't fail the whole batch, just log the error
            
        return chunks
    
    async def generate_embeddings(self, chunks: List[ContentChunk]) -> List[ContentChunk]:
        """Generate embeddings for all chunks in batches"""
        tasks = []
        
        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i:i + self.batch_size]
            task = self.generate_embeddings_batch(batch)
            tasks.append(task)
        
        # Process all batches
        results = await asyncio.gather(*tasks)
        
        # Flatten results
        processed_chunks = []
        for batch_result in results:
            processed_chunks.extend(batch_result)
            
        return processed_chunks


class AzureSearchIndexer:
    """Main class for indexing content to Azure AI Search"""
    
    def __init__(self):
        self.chunker = TextChunker()
        self.processor = ContentProcessor(self.chunker)
        self.embedding_generator = EmbeddingGenerator()
        
    def create_search_index(self):
        """Create or update the Azure AI Search index"""
        logger.info(f"Creating/updating search index: {SEARCH_INDEX_NAME}")
        
        # Define the index schema
        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SearchableField(name="packageId", type=SearchFieldDataType.String, 
                          filterable=True, facetable=True),
            SearchableField(name="filePath", type=SearchFieldDataType.String, 
                          filterable=True),
            SimpleField(name="contentType", type=SearchFieldDataType.String, 
                       filterable=True, facetable=True),
            SimpleField(name="chunkIndex", type=SearchFieldDataType.Int32, 
                       filterable=True, sortable=True),
            SearchableField(name="content", type=SearchFieldDataType.String, 
                          analyzer_name="en.lucene"),
            SearchableField(name="title", type=SearchFieldDataType.String, 
                          analyzer_name="en.lucene"),
            SearchableField(name="description", type=SearchFieldDataType.String, 
                          analyzer_name="en.lucene"),
            SearchableField(name="keywords", type=SearchFieldDataType.String, 
                          analyzer_name="en.lucene"),
            SimpleField(name="duration", type=SearchFieldDataType.Double, 
                       filterable=True, sortable=True),
            SimpleField(name="language", type=SearchFieldDataType.String, 
                       filterable=True, facetable=True),
            SimpleField(name="metadata", type=SearchFieldDataType.String),
            SimpleField(name="lastUpdated", type=SearchFieldDataType.DateTimeOffset, 
                       filterable=True, sortable=True),
            SearchField(
                name="contentVector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=EMBEDDING_DIMENSION,
                vector_search_profile_name="vector-profile"
            )
        ]
        
        # Configure vector search
        vector_search = VectorSearch(
            algorithms=[
                HnswAlgorithmConfiguration(
                    name="hnsw-config",
                    parameters={
                        "m": 4,
                        "efConstruction": 400,
                        "efSearch": 500,
                        "metric": "cosine"
                    }
                )
            ],
            profiles=[
                VectorSearchProfile(
                    name="vector-profile",
                    algorithm_configuration_name="hnsw-config"
                )
            ]
        )
        
        # Configure semantic search
        semantic_config = SemanticConfiguration(
            name="semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                title_field=SemanticField(field_name="title"),
                content_fields=[SemanticField(field_name="content")],
                keywords_fields=[SemanticField(field_name="keywords")]
            )
        )
        
        semantic_search = SemanticSearch(configurations=[semantic_config])
        
        # Create the index
        index = SearchIndex(
            name=SEARCH_INDEX_NAME,
            fields=fields,
            vector_search=vector_search,
            semantic_search=semantic_search
        )
        
        # Create or update the index
        try:
            index_client.create_or_update_index(index)
            logger.info("Search index created/updated successfully")
        except Exception as e:
            logger.error(f"Error creating/updating index: {e}")
            raise
    
    def process_package(self, package_id: str, package_data: Dict[str, Any]) -> List[ContentChunk]:
        """Process all extracts for a single package"""
        all_chunks = []
        prefix = package_data["prefix"]
        
        # Process text extracts
        if package_data.get("content_extracts", {}).get("text"):
            try:
                text_blob = package_data["content_extracts"]["text"]
                text_data = json.loads(container.get_blob_client(text_blob).download_blob().readall())
                chunks = self.processor.process_text_extract(package_id, text_data)
                all_chunks.extend(chunks)
                logger.info(f"Processed {len(chunks)} text chunks for {package_id}")
            except Exception as e:
                logger.error(f"Error processing text extracts for {package_id}: {e}")
        
        # Process PDF extracts
        if package_data.get("content_extracts", {}).get("pdf"):
            try:
                pdf_blob = package_data["content_extracts"]["pdf"]
                pdf_data = json.loads(container.get_blob_client(pdf_blob).download_blob().readall())
                chunks = self.processor.process_pdf_extract(package_id, pdf_data)
                all_chunks.extend(chunks)
                logger.info(f"Processed {len(chunks)} PDF chunks for {package_id}")
            except Exception as e:
                logger.error(f"Error processing PDF extracts for {package_id}: {e}")
        
        # Process image descriptions
        if package_data.get("content_extracts", {}).get("image"):
            try:
                image_blob = package_data["content_extracts"]["image"]
                image_data = json.loads(container.get_blob_client(image_blob).download_blob().readall())
                chunks = self.processor.process_image_descriptions(package_id, image_data)
                all_chunks.extend(chunks)
                logger.info(f"Processed {len(chunks)} image chunks for {package_id}")
            except Exception as e:
                logger.error(f"Error processing image descriptions for {package_id}: {e}")
        
        # Process audio transcriptions
        if package_data.get("content_extracts", {}).get("audio"):
            try:
                audio_blob = package_data["content_extracts"]["audio"]
                audio_data = json.loads(container.get_blob_client(audio_blob).download_blob().readall())
                chunks = self.processor.process_audio_transcriptions(package_id, audio_data)
                all_chunks.extend(chunks)
                logger.info(f"Processed {len(chunks)} audio chunks for {package_id}")
            except Exception as e:
                logger.error(f"Error processing audio transcriptions for {package_id}: {e}")
        
        # Process video insights
        if package_data.get("content_extracts", {}).get("video"):
            try:
                video_blob = package_data["content_extracts"]["video"]
                video_data = json.loads(container.get_blob_client(video_blob).download_blob().readall())
                chunks = self.processor.process_video_insights(package_id, video_data)
                all_chunks.extend(chunks)
                logger.info(f"Processed {len(chunks)} video chunks for {package_id}")
            except Exception as e:
                logger.error(f"Error processing video insights for {package_id}: {e}")
        
        return all_chunks
    
    async def index_chunks(self, chunks: List[ContentChunk]):
        """Index chunks to Azure AI Search"""
        if not chunks:
            return
            
        logger.info(f"Generating embeddings for {len(chunks)} chunks...")
        chunks_with_embeddings = await self.embedding_generator.generate_embeddings(chunks)
        
        # Convert to search documents
        documents = [chunk.to_search_document() for chunk in chunks_with_embeddings]
        
        # Upload in batches
        logger.info(f"Uploading {len(documents)} documents to search index...")
        
        for i in range(0, len(documents), BATCH_SIZE):
            batch = documents[i:i + BATCH_SIZE]
            try:
                result = search_client.upload_documents(documents=batch)
                logger.info(f"Uploaded batch {i//BATCH_SIZE + 1}/{(len(documents) + BATCH_SIZE - 1)//BATCH_SIZE}")
            except Exception as e:
                logger.error(f"Error uploading batch: {e}")
    
    async def process_all_packages(self):
        """Process all packages from the master manifest"""
        # Load master manifest
        try:
            master_manifest_blob = "scorm-output/MASTER_MANIFEST.json"
            manifest_data = json.loads(
                container.get_blob_client(master_manifest_blob).download_blob().readall()
            )
        except Exception as e:
            logger.error(f"Error loading master manifest: {e}")
            return
        
        packages = manifest_data.get("packages", {})
        total_packages = len(packages)
        logger.info(f"Found {total_packages} packages to process")
        
        # Create or update the search index
        self.create_search_index()
        
        # Process each package
        total_chunks = 0
        processed_packages = 0
        
        for package_id, package_data in packages.items():
            logger.info(f"\nProcessing package {processed_packages + 1}/{total_packages}: {package_id}")
            
            try:
                # Process package extracts
                chunks = self.process_package(package_id, package_data)
                
                if chunks:
                    # Index the chunks
                    await self.index_chunks(chunks)
                    total_chunks += len(chunks)
                    logger.info(f"Indexed {len(chunks)} chunks for {package_id}")
                else:
                    logger.info(f"No content to index for {package_id}")
                
                processed_packages += 1
                
            except Exception as e:
                logger.error(f"Error processing package {package_id}: {e}")
        
        # Save processing report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "packages_processed": processed_packages,
            "total_chunks_indexed": total_chunks,
            "index_name": SEARCH_INDEX_NAME,
            "chunking_config": {
                "chunk_size": CHUNK_SIZE,
                "chunk_overlap": CHUNK_OVERLAP
            },
            "embedding_model": AZURE_OPENAI_DEPLOYMENT,
            "embedding_dimension": EMBEDDING_DIMENSION
        }
        
        report_blob_name = f"scorm-output/search_indexing_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        report_client = container.get_blob_client(report_blob_name)
        report_client.upload_blob(
            json.dumps(report, indent=2),
            overwrite=True
        )
        
        logger.info(f"\n=== Indexing Complete ===")
        logger.info(f"Packages processed: {processed_packages}/{total_packages}")
        logger.info(f"Total chunks indexed: {total_chunks}")
        logger.info(f"Report saved to: {report_blob_name}")


async def main():
    """Main entry point"""
    indexer = AzureSearchIndexer()
    await indexer.process_all_packages()


if __name__ == "__main__":
    asyncio.run(main())