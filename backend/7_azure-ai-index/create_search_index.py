#!/usr/bin/env python3
"""
Create and manage Azure AI Search index for SCORM content
"""
import os
import sys
import io
from datetime import datetime
from typing import List
from dotenv import load_dotenv
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SimpleField,
    SearchableField,
    SearchField,
    VectorSearch,
    VectorSearchProfile,
    HnswAlgorithmConfiguration,
    VectorSearchAlgorithmKind,
    VectorSearchAlgorithmMetric,
    SearchFieldDataType,
    LexicalAnalyzer,
    LexicalAnalyzerName,
    ScoringProfile,
    TextWeights,
    TagScoringFunction,
    FreshnessScoringFunction,
    ScoringFunctionAggregation,
    SemanticConfiguration,
    SemanticSearch,
    SemanticField,
    SemanticPrioritizedFields,
    ComplexField
)

# Set UTF-8 encoding for stdout
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv()

class ScormSearchIndexCreator:
    def __init__(self):
        """Initialize the index creator with Azure credentials"""
        self.endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
        self.key = os.getenv("AZURE_SEARCH_KEY")
        self.index_name = os.getenv("SEARCH_INDEX_NAME", "SCORMScopeAI-scorm-content")
        
        if not self.endpoint or not self.key:
            raise ValueError("AZURE_SEARCH_ENDPOINT and AZURE_SEARCH_KEY must be set")
        
        self.credential = AzureKeyCredential(self.key)
        self.index_client = SearchIndexClient(
            endpoint=self.endpoint,
            credential=self.credential
        )
    
    def delete_index_if_exists(self):
        """Delete existing index if it exists"""
        try:
            self.index_client.delete_index(self.index_name)
            print(f"Deleted existing index: {self.index_name}")
        except Exception as e:
            print(f"No existing index to delete or error: {e}")
    
    def create_optimized_index(self):
        """Create an optimized hybrid search index for SCORM content"""
        print(f"Creating optimized hybrid search index: {self.index_name}")
        
        # Define fields
        fields = [
            # Key field
            SimpleField(
                name="id",
                type=SearchFieldDataType.String,
                key=True,
                sortable=True,
                filterable=True,
                facetable=False
            ),
            
            # Package and file metadata
            SearchableField(
                name="packageId",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=True,
                sortable=True,
                facetable=True,
                analyzer_name=LexicalAnalyzerName.KEYWORD
            ),
            SearchableField(
                name="packageTitle",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=True,
                sortable=True,
                facetable=False,
                analyzer_name=LexicalAnalyzerName.EN_MICROSOFT
            ),
            SearchableField(
                name="filePath",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="fileName",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=True,
                facetable=True
            ),
            SimpleField(
                name="contentType",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=True
            ),
            SimpleField(
                name="fileExtension",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=True
            ),
            
            # Main content fields
            SearchableField(
                name="content",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=False,
                sortable=False,
                facetable=False,
                analyzer_name=LexicalAnalyzerName.EN_MICROSOFT
            ),
            SearchableField(
                name="title",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=True,
                sortable=True,
                facetable=False,
                analyzer_name=LexicalAnalyzerName.EN_MICROSOFT
            ),
            SearchableField(
                name="description",
                type=SearchFieldDataType.String,
                searchable=True,
                filterable=False,
                sortable=False,
                facetable=False,
                analyzer_name=LexicalAnalyzerName.EN_MICROSOFT
            ),
            
            # Metadata fields
            SimpleField(
                name="language",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=True
            ),
            SimpleField(
                name="duration",
                type=SearchFieldDataType.Double,
                filterable=True,
                sortable=True,
                facetable=False
            ),
            SimpleField(
                name="pageNumber",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=True,
                facetable=False
            ),
            SimpleField(
                name="totalPages",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            
            # Collection fields
            SearchField(
                name="keywords",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                searchable=True,
                filterable=True,
                facetable=True
            ),
            SearchField(
                name="topics",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                searchable=True,
                filterable=True,
                facetable=True
            ),
            SearchField(
                name="tags",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                searchable=True,
                filterable=True,
                facetable=True
            ),
            SearchField(
                name="authors",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                searchable=True,
                filterable=True,
                facetable=True
            ),
            
            # Processing metadata
            SimpleField(
                name="sourceFile",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="contentSubtype",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=True
            ),
            SimpleField(
                name="processingTimestamp",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
                facetable=False
            ),
            SimpleField(
                name="lastUpdated",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
                facetable=False
            ),
            
            # Chunking info
            SimpleField(
                name="chunkId",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="chunkIndex",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=True,
                facetable=False
            ),
            SimpleField(
                name="totalChunks",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="parentId",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            
            # Image-specific fields
            SimpleField(
                name="imageWidth",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="imageHeight",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            SimpleField(
                name="imageFormat",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=True
            ),
            
            # Video-specific fields
            SimpleField(
                name="videoId",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=False,
                facetable=False
            ),
            
            # Store metadata as JSON
            SimpleField(
                name="metadata",
                type=SearchFieldDataType.String,
                filterable=False,
                sortable=False,
                facetable=False
            ),
            
            # Vector fields for semantic search
            SearchField(
                name="contentVector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,  # text-embedding-ada-002 dimensions
                vector_search_profile_name="vector-profile"
            ),
            SearchField(
                name="titleVector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,
                vector_search_profile_name="vector-profile"
            )
        ]
        
        # Configure vector search
        vector_search = VectorSearch(
            algorithms=[
                HnswAlgorithmConfiguration(
                    name="hnsw-algorithm",
                    kind=VectorSearchAlgorithmKind.HNSW,
                    parameters={
                        "m": 4,
                        "efConstruction": 400,
                        "efSearch": 500,
                        "metric": VectorSearchAlgorithmMetric.COSINE
                    }
                )
            ],
            profiles=[
                VectorSearchProfile(
                    name="vector-profile",
                    algorithm_configuration_name="hnsw-algorithm"
                )
            ]
        )
        
        # Configure semantic search
        semantic_config = SemanticConfiguration(
            name="semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                title_field=SemanticField(field_name="title"),
                content_fields=[
                    SemanticField(field_name="content"),
                    SemanticField(field_name="description")
                ],
                keywords_fields=[
                    SemanticField(field_name="keywords"),
                    SemanticField(field_name="topics"),
                    SemanticField(field_name="tags")
                ]
            )
        )
        
        semantic_search = SemanticSearch(
            configurations=[semantic_config],
            default_configuration_name="semantic-config"
        )
        
        # Configure scoring profiles
        scoring_profiles = [
            ScoringProfile(
                name="content-boost",
                text_weights=TextWeights(
                    weights={
                        "title": 5.0,
                        "content": 3.0,
                        "keywords": 4.0,
                        "topics": 4.0,
                        "description": 2.0
                    }
                )
            ),
            ScoringProfile(
                name="metadata-boost",
                text_weights=TextWeights(
                    weights={
                        "packageTitle": 3.0,
                        "title": 4.0,
                        "tags": 3.5,
                        "keywords": 3.5
                    }
                )
            )
        ]
        
        # Create the index
        index = SearchIndex(
            name=self.index_name,
            fields=fields,
            vector_search=vector_search,
            semantic_search=semantic_search,
            scoring_profiles=scoring_profiles,
            default_scoring_profile="content-boost"
        )
        
        try:
            result = self.index_client.create_or_update_index(index)
            print(f"✅ Created optimized hybrid index: {result.name}")
            print(f"  - Fields: {len(result.fields)}")
            print(f"  - Vector search: Enabled with text-embedding-ada-002")
            print(f"  - Semantic search: Enabled")
            print(f"  - Scoring profiles: {len(result.scoring_profiles)}")
            
            # List collection fields
            collection_fields = [f.name for f in result.fields 
                               if hasattr(f, 'type') and 
                               str(f.type).startswith('Collection')]
            print(f"  - Collection fields: {', '.join(collection_fields)}")
            
            return result
            
        except Exception as e:
            print(f"❌ Error creating index: {e}")
            raise
    
    def get_index_statistics(self):
        """Get statistics about the index"""
        try:
            stats = self.index_client.get_index_statistics(self.index_name)
            print(f"\nIndex Statistics for '{self.index_name}':")
            print(f"  - Document Count: {stats.document_count:,}")
            print(f"  - Storage Size: {stats.storage_size:,} bytes")
        except Exception as e:
            print(f"Error getting index statistics: {e}")

def main():
    """Main function to create the index"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Create Azure AI Search index for SCORM content')
    parser.add_argument('--recreate', action='store_true', 
                       help='Force recreate the index (deletes existing data)')
    parser.add_argument('--stats-only', action='store_true',
                       help='Only show index statistics')
    
    args = parser.parse_args()
    
    print("="*60)
    print("SCORM CONTENT SEARCH INDEX SETUP")
    print("="*60)
    
    creator = ScormSearchIndexCreator()
    
    if args.stats_only:
        creator.get_index_statistics()
        return
    
    # Check if index exists
    try:
        existing_index = creator.index_client.get_index(creator.index_name)
        print(f"ℹ️  Index '{creator.index_name}' already exists")
        
        if not args.recreate:
            print("Use --recreate flag to force recreation")
            creator.get_index_statistics()
            return
        else:
            print("⚠️  Recreating index (existing data will be deleted)")
            creator.delete_index_if_exists()
    except:
        print(f"📝 Index '{creator.index_name}' doesn't exist, creating new index")
    
    # Create the optimized index
    index = creator.create_optimized_index()
    
    if index:
        print("\n✅ Index creation complete!")
        creator.get_index_statistics()
    
    print("\nNext steps:")
    print("1. Run 'python scorm_indexer.py' to index your SCORM content")
    print("2. Use 'python search_query.py' to test searches")

if __name__ == "__main__":
    main()