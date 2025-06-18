import os
import requests
from urllib.parse import urlparse
from typing import Optional
from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env

class VideoIndexerClient:
    def __init__(self):
        self.api_endpoint = os.getenv("VIDEO_INDEXER_API_ENDPOINT", "https://api.videoindexer.ai")
        self.account_id = os.getenv("VIDEO_INDEXER_ACCOUNT_ID")
        self.access_token = os.getenv("VIDEO_INDEXER_ACCESS_TOKEN")
        self.subscription_key = os.getenv("VIDEO_INDEXER_SUBSCRIPTION_KEY")
        self.location = os.getenv("VIDEO_INDEXER_LOCATION", "eastus2")

    def upload_video_url(
        self,
        video_name: str,
        video_url: str,
        privacy: str = "Private",
        file_name: Optional[str] = None,
        is_searchable: bool = True,
        indexing_preset: str = "Default",
        streaming_preset: str = "Default",
        send_success_email: bool = False,
        use_managed_identity: bool = False,
        prevent_duplicates: bool = False,
        video_description: str = ""
    ) -> dict:
        """
        Uploads a video to Azure Video Indexer using a public video URL.
        """
        if not file_name:
            parsed_url = urlparse(video_url)
            file_name = os.path.basename(parsed_url.path)

        url = f"{self.api_endpoint}/{self.location}/Accounts/{self.account_id}/Videos"
        params = {
            "name": video_name,
            "privacy": privacy,
            "videoUrl": video_url,
            "fileName": file_name,
            "isSearchable": str(is_searchable).lower(),
            "indexingPreset": indexing_preset,
            "streamingPreset": streaming_preset,
            "sendSuccessEmail": str(send_success_email).lower(),
            "useManagedIdentityToDownloadVideo": str(use_managed_identity).lower(),
            "preventDuplicates": str(prevent_duplicates).lower(),
            "accessToken": self.access_token,
            "description": video_description
        }
        headers = {
            "Cache-Control": "no-cache",
            "Ocp-Apim-Subscription-Key": self.subscription_key
        }
        response = requests.post(url, params=params, headers=headers)
        response.raise_for_status()
        return response.json()

    def get_video_index(
        self,
        video_id: str,
        included_insights: str = "AudioEffects,Blocks,Brands,Clapperboards,DetectedObjects,Emotions,FramePatterns,Keywords,Labels,Logos,Ocr,Scenes,Sentiments,Shots,Speakers,Topics,Transcript,VisualContentModeration",
        re_translate: bool = False,
        include_streaming_urls: bool = True,
        include_summarized_insights: bool = True
    ) -> dict:
        """
        Gets the video index from Azure Video Indexer.
        """
        url = f"{self.api_endpoint}/{self.location}/Accounts/{self.account_id}/Videos/{video_id}/Index"
        params = {
            "reTranslate": str(re_translate).lower(),
            "includeStreamingUrls": str(include_streaming_urls).lower(),
            "includedInsights": included_insights,
            "includeSummarizedInsights": str(include_summarized_insights).lower(),
            "accessToken": self.access_token
        }
        headers = {
            "Cache-Control": "no-cache",
            "Ocp-Apim-Subscription-Key": self.subscription_key
        }
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        return response.json()