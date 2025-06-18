from typing import Annotated
from pydantic import BaseModel

from semantic_kernel.data import (
    VectorStoreRecordDataField,
    VectorStoreRecordKeyField,
    VectorStoreRecordVectorField,
    vectorstoremodel,
)

@vectorstoremodel
class ScormExtractSampleClass(BaseModel):
    # key field in your index
    chunk_id: Annotated[str, VectorStoreRecordKeyField]
    # optional parent
    parent_id: Annotated[str | None, VectorStoreRecordDataField()] = None
    # the text content to search over
    chunk: Annotated[
        str,
        VectorStoreRecordDataField(is_full_text_searchable=True),
    ]
    # optional title
    title: Annotated[str | None, VectorStoreRecordDataField()] = None
    # your vector field must match "text_vector"
    text_vector: Annotated[
        list[float] | None,
        VectorStoreRecordVectorField(
            dimensions=1536,
            vector_name="text_vector",
            vector_search_profile="rag-suncor-scorm-azureOpenAi-text-profile",
        ),
    ] = None