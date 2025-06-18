import asyncio
import os
import re
from typing import Annotated, List
from pydantic import BaseModel
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureTextEmbedding
from semantic_kernel.connectors.memory.azure_ai_search import AzureAISearchCollection
from semantic_kernel.data import VectorSearchOptions
from semantic_kernel.contents import ChatHistory, StreamingChatMessageContent
from scorm_chat.chat_completion_services import Services, get_chat_completion_service_and_request_settings

from semantic_kernel.data.vector_search import add_vector_to_records

from semantic_kernel.functions import (
    KernelFunctionFromPrompt,
    KernelParameterMetadata,
)
from scorm_chat.scorm_data_model import ScormExtractSampleClass

from dotenv import load_dotenv, find_dotenv
# Load environment variables from .env file
load_dotenv(find_dotenv())

# sanity-check required keys
for var in (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_AI_SEARCH_ENDPOINT",
    "AZURE_AI_SEARCH_API_KEY",
):
    if not os.getenv(var):
        raise RuntimeError(f"Missing required env var: {var}")

COLLECTION_NAME = "rag-suncor-scorm"

chat_completion_service, request_settings = get_chat_completion_service_and_request_settings(Services.AZURE_OPENAI)

# chat_completion_service = AzureChatCompletion(
#     deployment_name= os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME"),
#     api_key= os.getenv("AZURE_OPENAI_API_KEY"),
#     endpoint= os.getenv("AZURE_OPENAI_ENDPOINT"),
#     service_id="aoai-4o"
# )

chat_completion_service2 = AzureChatCompletion(
    deployment_name= os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME2"),
    api_key= os.getenv("AZURE_OPENAI_API_KEY"),
    endpoint= os.getenv("AZURE_OPENAI_ENDPOINT"),
    service_id="aoai-4.1"
)


# --------------------------------------------------------------------------
# Helper to create a kernel with Azure Chat Completion
# --------------------------------------------------------------------------
def _create_kernel() -> Kernel:
    kernel = Kernel()
    
    kernel.add_service(chat_completion_service2)
    
    return kernel

print("AOAI endpoint:", os.getenv("AZURE_OPENAI_ENDPOINT"))
print("AOAI key set? ", bool(os.getenv("AZURE_OPENAI_API_KEY")))
# --------------------------------------------------------------------------
# FAQ‐search “agent”
# --------------------------------------------------------------------------
async def scorm_agent(query: str) -> str:
    # set up embeddings + ACS collection
    emb = AzureTextEmbedding(
        service_id="emb",
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        deployment_name="text-embedding-ada-002",
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        
    )
    sk = Kernel()
    sk.add_service(emb)

    coll = AzureAISearchCollection(
        collection_name=COLLECTION_NAME,
        data_model_type=ScormExtractSampleClass,
        kernel=sk,
        endpoint=os.getenv("AZURE_AI_SEARCH_ENDPOINT"),
        api_key=os.getenv("AZURE_AI_SEARCH_API_KEY"),
    )
    # (optional) upsert vectors on first run
    # await add_vector_to_records(...)

    vec = (await emb.generate_raw_embeddings([query]))[0]
    results = await coll.vectorized_search(
        vector=vec, options=VectorSearchOptions(vector_field_name="text_vector")
    )
    top_chunks: list[str] = []
    async for r in results.results:
        top_chunks.append(r.record.chunk)
        if len(top_chunks) == 3:
            break
        
    return "\n".join(f"{i+1}. {chunk}" for i, chunk in enumerate(top_chunks))
        
# --------------------------------------------------------------------------
# Agent instructions
# --------------------------------------------------------------------------
SUMMARY_AGENT_INSTRUCTIONS = """

You are SCORM, Suncor's friendly assistant, helping search, summarize and analyze SCORM Files. 
Before responding, please reference any manifests that list SCORM extracts that are relevant to the user's question.
Provide a concise answer to the user's question, using the SCORM extracts provided as context.
Be sure to bold any list headers in your response, and use bullet points where appropriate.
After your answerm, provide a list of the SCORM extracts you used to answer the question, in the format:

**Bold File Name**:  description of the file

Inputs Provided:
User question: {{$input}}

SCORM EXTRACTS snippets: {{$scorm}}
"""


summary_function = KernelFunctionFromPrompt(
    function_name="summarize",
    prompt=SUMMARY_AGENT_INSTRUCTIONS
)


# --------------------------------------------------------------------------
# Main chat runner (updated for streaming + history)
# --------------------------------------------------------------------------
async def run_chat(user_prompt: str):
    # 1. Retrieve SCORM context as before
    scorm_ctx = await scorm_agent(user_prompt)

    # 2. Initialize chat history with a system message (customize as needed)
    system_message = (
        "You are SCORM, Suncor's friendly assistant. "
        "Use the provided SCORM context to answer concisely."
    )
    chat_history = ChatHistory(system_message=system_message)

    # 3. Add user prompt + SCORM context to history
    chat_history.add_user_message(user_prompt)
    # tag the SCORM excerpts as assistant/context
    chat_history.add_assistant_message(f"SCORM context:\n{scorm_ctx}")

    # 4. Stream the response
    print("SCORM:> ", end="", flush=True)
    chunks: list[StreamingChatMessageContent] = []
    async for chunk in chat_completion_service2.get_streaming_chat_message_content(
        chat_history=chat_history,
        settings=request_settings,
    ):
        if chunk:
            chunks.append(chunk)
            print(chunk, end="", flush=True)
    print()

# 6. Combine into a single message
    full_msg = sum(chunks[1:], chunks[0]) if chunks else StreamingChatMessageContent(text="")

    # 7. Clean up response (strip markdown fences, etc.)
    import re
    content = full_msg
    response = content.content if hasattr(content, "content") else str(content)
    response = re.sub(
        r"^```(?:markdown)?\s*|```$", "", 
        response.strip(), 
        flags=re.MULTILINE
    )
    print(response)
    return response
