import os
import requests
from urllib.parse import urlparse, quote
from typing import Optional
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential, ClientSecretCredential
import logging

load_dotenv()  # Load environment variables from .env

logger = logging.getLogger(__name__)

class VideoIndexerClient:
    def __init__(self):
        self.api_endpoint = os.getenv("VIDEO_INDEXER_API_ENDPOINT", "https://api.videoindexer.ai")
        self.account_id = os.getenv("VIDEO_INDEXER_ACCOUNT_ID")
        self.location = os.getenv("VIDEO_INDEXER_LOCATION", "eastus2")
        
        # Check if we have a static access token
        self.static_access_token = os.getenv("VIDEO_INDEXER_ACCESS_TOKEN")
        
        if self.static_access_token:
            logger.info("Using static Video Indexer access token from environment")
            self.use_static_token = True
        else:
            logger.info("No static token found, will use dynamic token generation")
            self.use_static_token = False
            
            # Azure AD authentication details for dynamic token generation
            self.subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
            self.resource_group = os.getenv("VIDEO_INDEXER_RESOURCE_GROUP")
            self.account_name = os.getenv("VIDEO_INDEXER_ACCOUNT_NAME")
            
            # Initialize Azure credential
            if os.getenv("AZURE_CLIENT_ID") and os.getenv("AZURE_CLIENT_SECRET"):
                self.credential = ClientSecretCredential(
                    tenant_id=os.getenv("AZURE_TENANT_ID"),
                    client_id=os.getenv("AZURE_CLIENT_ID"),
                    client_secret=os.getenv("AZURE_CLIENT_SECRET")
                )
                logger.info("Using Service Principal authentication")
            else:
                self.credential = DefaultAzureCredential()
                logger.info("Using DefaultAzureCredential authentication")
        
        self._access_token = None
        self._token_expiry = None
    
    def get_access_token(self) -> str:
        """Get access token - either static or dynamically generated"""
        if self.use_static_token:
            return self.static_access_token
        
        # Dynamic token generation
        logger.info("Getting fresh Video Indexer access token...")
        
        # Get ARM access token
        arm_token = self.credential.get_token("https://management.azure.com/.default").token
        
        # Generate Video Indexer access token
        url = f"https://management.azure.com/subscriptions/{self.subscription_id}/resourceGroups/{self.resource_group}/providers/Microsoft.VideoIndexer/accounts/{self.account_name}/generateAccessToken?api-version=2024-01-01"
        
        headers = {
            "Authorization": f"Bearer {arm_token}",
            "Content-Type": "application/json"
        }
        
        body = {
            "permissionType": "Contributor",
            "scope": "Account"
        }
        
        response = requests.post(url, headers=headers, json=body)
        
        if response.status_code != 200:
            raise Exception(f"Failed to get Video Indexer token: {response.status_code} - {response.text}")
        
        self._access_token = response.json()["accessToken"]
        logger.info("Successfully obtained Video Indexer access token")
        
        return self._access_token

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

        # Get access token
        access_token = self.get_access_token()

        # Build URL
        url = f"{self.api_endpoint}/{self.location}/Accounts/{self.account_id}/Videos"
        
        # Build query parameters according to API documentation
        # All parameters go in the URL, not the body
        params = {
            "name": video_name,
            "privacy": privacy,
            "videoUrl": video_url,  # This will be URL-encoded by requests
            "isSearchable": str(is_searchable).lower(),  # Convert bool to lowercase string
            "indexingPreset": indexing_preset,
            "streamingPreset": streaming_preset,
            "sendSuccessEmail": str(send_success_email).lower(),
            "useManagedIdentityToDownloadVideo": str(use_managed_identity).lower(),
            "preventDuplicates": str(prevent_duplicates).lower(),
            "accessToken": access_token
        }
        
        # Add optional parameters
        if file_name:
            params["fileName"] = file_name
        if video_description:
            params["description"] = video_description
        
        # Headers - minimal, as shown in your working example
        headers = {
            "Cache-Control": "no-cache"
        }
        
        # If you have a subscription key (though it seems optional based on your example)
        subscription_key = os.getenv("VIDEO_INDEXER_SUBSCRIPTION_KEY")
        if subscription_key:
            headers["Ocp-Apim-Subscription-Key"] = subscription_key
        
        try:
            # Make the POST request with empty body
            # The requests library will URL-encode the params automatically
            logger.info(f"Uploading video to: {url}")
            logger.debug(f"Parameters: {params}")
            
            response = requests.post(url, params=params, headers=headers)
            
            # If we get 401 and using static token, can't retry with new token
            if response.status_code == 401 and self.use_static_token:
                logger.error("Got 401 Unauthorized with static token. Token may be expired.")
                logger.error("Please update VIDEO_INDEXER_ACCESS_TOKEN in your .env file")
            elif response.status_code == 401 and not self.use_static_token:
                logger.warning("Got 401, retrying with fresh token...")
                access_token = self.get_access_token()
                params["accessToken"] = access_token
                response = requests.post(url, params=params, headers=headers)
            
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error: {e}")
            logger.error(f"Response: {response.text}")
            logger.error(f"Request URL: {response.request.url}")
            raise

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
        # Get access token
        access_token = self.get_access_token()
        
        url = f"{self.api_endpoint}/{self.location}/Accounts/{self.account_id}/Videos/{video_id}/Index"
        
        params = {
            "accessToken": access_token
        }
        
        # Add optional parameters with correct boolean formatting
        if re_translate:
            params["reTranslate"] = "true"
        if include_streaming_urls:
            params["includeStreamingUrls"] = "true"
        if included_insights:
            params["includedInsights"] = included_insights
        if include_summarized_insights:
            params["includeSummarizedInsights"] = "true"
        
        headers = {
            "Cache-Control": "no-cache"
        }
        
        # If you have a subscription key
        subscription_key = os.getenv("VIDEO_INDEXER_SUBSCRIPTION_KEY")
        if subscription_key:
            headers["Ocp-Apim-Subscription-Key"] = subscription_key
        
        try:
            response = requests.get(url, params=params, headers=headers)
            
            # If we get 401 and using static token, can't retry with new token
            if response.status_code == 401 and self.use_static_token:
                logger.error("Got 401 Unauthorized with static token. Token may be expired.")
                logger.error("Please update VIDEO_INDEXER_ACCESS_TOKEN in your .env file")
            elif response.status_code == 401 and not self.use_static_token:
                logger.warning("Got 401, retrying with fresh token...")
                access_token = self.get_access_token()
                params["accessToken"] = access_token
                response = requests.get(url, params=params, headers=headers)
            
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error: {e}")
            logger.error(f"Response: {response.text}")
            raise