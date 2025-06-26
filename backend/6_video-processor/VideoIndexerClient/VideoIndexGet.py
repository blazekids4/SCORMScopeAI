import requests

def get_video_index_from_videoindexer(
    api_endpoint: str,
    account_id: str,
    video_id: str,
    access_token: str,
    included_insights: str = "AudioEffects,Blocks,Brands,Clapperboards,DetectedObjects,Emotions,FramePatterns,Keywords,Labels,Logos,Ocr,Scenes,Sentiments,Shots,Speakers,Topics,Transcript,VisualContentModeration",
    re_translate: bool = False,
    include_streaming_urls: bool = True,
    include_summarized_insights: bool = True,
    subscription_key: str = ""
) -> dict:
    """
    Gets the video index from Azure Video Indexer.

    :param api_endpoint: The Video Indexer API endpoint (e.g., 'https://api.videoindexer.ai')
    :param account_id: The Video Indexer account ID
    :param video_id: The video ID to retrieve the index for
    :param access_token: The access token for authentication
    :param included_insights: Comma-separated list of insights to include
    :param re_translate: Whether to re-translate
    :param include_streaming_urls: Whether to include streaming URLs
    :param include_summarized_insights: Whether to include summarized insights
    :param subscription_key: Ocp-Apim-Subscription-Key for the API
    :return: The response from the API as a dictionary
    """
    url = (
        f"{api_endpoint}/eastus2/Accounts/{account_id}/Videos/{video_id}/Index"
    )
    params = {
        "reTranslate": str(re_translate).lower(),
        "includeStreamingUrls": str(include_streaming_urls).lower(),
        "includedInsights": included_insights,
        "includeSummarizedInsights": str(include_summarized_insights).lower(),
        "accessToken": access_token
    }
    headers = {
        "Cache-Control": "no-cache",
        "Ocp-Apim-Subscription-Key": subscription_key
    }
    response = requests.get(url, params=params, headers=headers)
    response.raise_for_status()
    return response.json()


