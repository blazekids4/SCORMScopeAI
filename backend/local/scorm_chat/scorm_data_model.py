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
    # key field in your index - matches actual index schema
    id: Annotated[str, VectorStoreRecordKeyField]
    # optional parent - matches actual index field name (camelCase)
    packageId: Annotated[str | None, VectorStoreRecordDataField()] = None
    # the text content to search over - matches actual index field name
    content: Annotated[
        str,
        VectorStoreRecordDataField(is_full_text_searchable=True),
    ]
    # optional title - matches actual index field name (camelCase)
    packageTitle: Annotated[str | None, VectorStoreRecordDataField()] = None
    # your vector field must match the actual vector field name in the index
    contentVector: Annotated[
        list[float] | None,
        VectorStoreRecordVectorField(
            dimensions=1536,
            vector_name="contentVector",
            vector_search_profile="vector-profile",
        ),
    ] = None