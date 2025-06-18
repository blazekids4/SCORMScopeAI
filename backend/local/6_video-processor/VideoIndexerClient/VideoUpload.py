import requests

def upload_video_to_videoindexer(
    api_endpoint: str,
    account_id: str,
    access_token: str,
    video_name: str,
    privacy: str,
    video_url: str,
    file_name: str,
    is_searchable: bool = True,
    indexing_preset: str = "Default",
    streaming_preset: str = "Default",
    send_success_email: bool = False,
    use_managed_identity: bool = False,
    prevent_duplicates: bool = False,
    subscription_key: str = ""
) -> dict:
    """
    Uploads a video to Azure Video Indexer using a public video URL.

    :param api_endpoint: The Video Indexer API endpoint (e.g., 'https://api.videoindexer.ai')
    :param account_id: The Video Indexer account ID
    :param access_token: The access token for authentication
    :param video_name: The name for the video
    :param privacy: Privacy setting ('Private' or 'Public')
    :param video_url: The public URL of the video to upload
    :param file_name: The file name for the video
    :param is_searchable: Whether the video is searchable
    :param indexing_preset: Indexing preset
    :param streaming_preset: Streaming preset
    :param send_success_email: Whether to send a success email
    :param use_managed_identity: Use managed identity to download video
    :param prevent_duplicates: Prevent duplicate uploads
    :param subscription_key: Ocp-Apim-Subscription-Key for the API
    :return: The response from the API as a dictionary
    """
    url = (
        f"{api_endpoint}/eastus2/Accounts/{account_id}/Videos"
    )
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
        "accessToken": access_token
    }
    headers = {
        "Cache-Control": "no-cache",
        "Ocp-Apim-Subscription-Key": subscription_key
    }
    response = requests.post(url, params=params, headers=headers)
    response.raise_for_status()
    return response.json()


# response

# HTTP/1.1 200 OK

# content-type: application/json; charset=utf-8

# {
#     "accountId": "11958b28-3be9-4bf3-b1ac-e16e5ab4fdf2",
#     "id": "ukweptjw80",
#     "partition": null,
#     "externalId": null,
#     "metadata": null,
#     "name": "VideoIndexerPremium4GBB",
#     "description": null,
#     "created": "2025-05-21T17:14:15.6033333+00:00",
#     "lastModified": "2025-05-21T17:14:15.6033333+00:00",
#     "lastIndexed": "2025-05-21T17:14:15.6033333+00:00",
#     "privacyMode": "Private",
#     "userName": "Justin Lyons",
#     "isOwned": true,
#     "isBase": true,
#     "hasSourceVideoFile": true,
#     "state": "Uploaded",
#     "moderationState": "OK",
#     "reviewState": "None",
#     "isSearchable": true,
#     "processingProgress": "1%",
#     "durationInSeconds": 0,
#     "thumbnailVideoId": "ukweptjw80",
#     "thumbnailId": "00000000-0000-0000-0000-000000000000",
#     "searchMatches": [],
#     "indexingPreset": "Default",
#     "streamingPreset": "Default",
#     "sourceLanguage": "en-US",
#     "sourceLanguages": ["en-US"],
#     "personModelId": "00000000-0000-0000-0000-000000000000"
# }