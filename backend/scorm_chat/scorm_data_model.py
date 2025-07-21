from typing import Optional
from pydantic import BaseModel

class ScormExtractSampleClass(BaseModel):
    """Data model for SCORM content extraction"""
    
    # key field in your index - matches actual index schema
    id: str
    # optional parent - matches actual index field name (camelCase)
    packageId: Optional[str] = None
    # the text content to search over - matches actual index field name
    content: str
    # optional title - matches actual index field name (camelCase)
    packageTitle: Optional[str] = None
    # content type for filtering
    contentType: Optional[str] = None
    # file path information
    filePath: Optional[str] = None
    # chunk information
    chunkIndex: Optional[int] = None
    totalChunks: Optional[int] = None
    # vector field (as list of floats)
    contentVector: Optional[list[float]] = None