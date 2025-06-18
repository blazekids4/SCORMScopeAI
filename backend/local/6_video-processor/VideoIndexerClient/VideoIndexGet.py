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


# response

# HTTP response
# HTTP/1.1 200 OK

# content-type: application/json; charset=utf-8

# {
#     "partition": null,
#     "description": null,
#     "privacyMode": "Private",
#     "state": "Processed",
#     "accountId": "11958b28-3be9-4bf3-b1ac-e16e5ab4fdf2",
#     "id": "ukweptjw80",
#     "name": "VideoIndexerPremium4GBB",
#     "userName": "Justin Lyons",
#     "created": "2025-05-21T17:14:15.5533333+00:00",
#     "isOwned": true,
#     "isEditable": true,
#     "isBase": true,
#     "durationInSeconds": 28,
#     "duration": "0:00:28.565333",
#     "summarizedInsights": {
#         "name": "VideoIndexerPremium4GBB",
#         "id": "ukweptjw80",
#         "privacyMode": "Private",
#         "duration": {
#             "time": "0:00:28.565333",
#             "seconds": 28.6
#         },
#         "thumbnailVideoId": "ukweptjw80",
#         "thumbnailId": "4f090ee3-375e-4ad1-8e74-e458a68a1c08",
#         "faces": [],
#         "keywords": [{
#             "isTranscript": false,
#             "id": 1,
#             "name": "hazards",
#             "appearances": [{
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:26.04",
#                 "startSeconds": 15,
#                 "endSeconds": 26
#             }]
#         }, {
#             "isTranscript": false,
#             "id": 2,
#             "name": "safety",
#             "appearances": [{
#                 "startTime": "0:00:01",
#                 "endTime": "0:00:04.04",
#                 "startSeconds": 1,
#                 "endSeconds": 4
#             }, {
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:28.04",
#                 "startSeconds": 15,
#                 "endSeconds": 28
#             }]
#         }, {
#             "isTranscript": false,
#             "id": 3,
#             "name": "responsible",
#             "appearances": [{
#                 "startTime": "0:00:01",
#                 "endTime": "0:00:04.04",
#                 "startSeconds": 1,
#                 "endSeconds": 4
#             }, {
#                 "startTime": "0:00:27",
#                 "endTime": "0:00:28.04",
#                 "startSeconds": 27,
#                 "endSeconds": 28
#             }]
#         }, {
#             "isTranscript": false,
#             "id": 4,
#             "name": "employer",
#             "appearances": [{
#                 "startTime": "0:00:06",
#                 "endTime": "0:00:06.04",
#                 "startSeconds": 6,
#                 "endSeconds": 6
#             }, {
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:20.04",
#                 "startSeconds": 15,
#                 "endSeconds": 20
#             }]
#         }, {
#             "isTranscript": false,
#             "id": 5,
#             "name": "assess",
#             "appearances": [{
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:26.04",
#                 "startSeconds": 15,
#                 "endSeconds": 26
#             }]
#         }, {
#             "isTranscript": false,
#             "id": 6,
#             "name": "identify",
#             "appearances": [{
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:26.04",
#                 "startSeconds": 15,
#                 "endSeconds": 26
#             }]
#         }],
#         "sentiments": [{
#             "sentimentKey": "Neutral",
#             "seenDurationRatio": 1,
#             "appearances": [{
#                 "startTime": "0:00:00",
#                 "endTime": "0:00:28.565333",
#                 "startSeconds": 0,
#                 "endSeconds": 28.6
#             }]
#         }],
#         "emotions": [],
#         "audioEffects": [],
#         "labels": [{
#             "id": 1,
#             "name": "text",
#             "appearances": [{
#                 "confidence": 0.9587,
#                 "startTime": "0:00:01",
#                 "endTime": "0:00:04.04",
#                 "startSeconds": 1,
#                 "endSeconds": 4
#             }, {
#                 "confidence": 0.9991,
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:26.04",
#                 "startSeconds": 15,
#                 "endSeconds": 26
#             }]
#         }, {
#             "id": 2,
#             "name": "font",
#             "appearances": [{
#                 "confidence": 0.9554,
#                 "startTime": "0:00:01",
#                 "endTime": "0:00:03.04",
#                 "startSeconds": 1,
#                 "endSeconds": 3
#             }, {
#                 "confidence": 0.9527,
#                 "startTime": "0:00:15",
#                 "endTime": "0:00:25.04",
#                 "startSeconds": 15,
#                 "endSeconds": 25
#             }]
#         }, {
#             "id": 4,
#             "name": "person",
#             "appearances": [{
#                 "confidence": 0.9888,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:14.04",
#                 "startSeconds": 5,
#                 "endSeconds": 14
#             }]
#         }, {
#             "id": 9,
#             "name": "clothing",
#             "appearances": [{
#                 "confidence": 0.9683,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:14.04",
#                 "startSeconds": 5,
#                 "endSeconds": 14
#             }]
#         }, {
#             "id": 13,
#             "name": "outdoor",
#             "appearances": [{
#                 "confidence": 0.9621,
#                 "startTime": "0:00:07",
#                 "endTime": "0:00:14.04",
#                 "startSeconds": 7,
#                 "endSeconds": 14
#             }]
#         }, {
#             "id": 3,
#             "name": "human face",
#             "appearances": [{
#                 "confidence": 0.9966,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:06.04",
#                 "startSeconds": 5,
#                 "endSeconds": 6
#             }, {
#                 "confidence": 0.9969,
#                 "startTime": "0:00:10",
#                 "endTime": "0:00:14.04",
#                 "startSeconds": 10,
#                 "endSeconds": 14
#             }]
#         }, {
#             "id": 12,
#             "name": "sky",
#             "appearances": [{
#                 "confidence": 0.992,
#                 "startTime": "0:00:07",
#                 "endTime": "0:00:09.04",
#                 "startSeconds": 7,
#                 "endSeconds": 9
#             }]
#         }, {
#             "id": 5,
#             "name": "tie",
#             "appearances": [{
#                 "confidence": 0.9818,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:06.04",
#                 "startSeconds": 5,
#                 "endSeconds": 6
#             }]
#         }, {
#             "id": 6,
#             "name": "necktie",
#             "appearances": [{
#                 "confidence": 0.9762,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:05.04",
#                 "startSeconds": 5,
#                 "endSeconds": 5
#             }]
#         }, {
#             "id": 7,
#             "name": "man",
#             "appearances": [{
#                 "confidence": 0.9757,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:05.04",
#                 "startSeconds": 5,
#                 "endSeconds": 5
#             }]
#         }, {
#             "id": 8,
#             "name": "formal wear",
#             "appearances": [{
#                 "confidence": 0.9614,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:05.04",
#                 "startSeconds": 5,
#                 "endSeconds": 5
#             }]
#         }, {
#             "id": 10,
#             "name": "shirt",
#             "appearances": [{
#                 "confidence": 0.9556,
#                 "startTime": "0:00:05",
#                 "endTime": "0:00:05.04",
#                 "startSeconds": 5,
#                 "endSeconds": 5
#             }]
#         }, {
#             "id": 11,
#             "name": "businessperson",
#             "appearances": [{
#                 "confidence": 0.9513,
#                 "startTime": "0:00:06",
#                 "endTime": "0:00:06.04",
#                 "startSeconds": 6,
#                 "endSeconds": 6
#             }]
#         }],
#         "framePatterns": [{
#             "displayName": null,
#             "id": 1,
#             "name": "Black",
#             "appearances": [{
#                 "confidence": 0,
#                 "startTime": "0:00:00",
#                 "endTime": "0:00:00.24",
#                 "startSeconds": 0,
#                 "endSeconds": 0.2
#             }, {
#                 "confidence": 0,
#                 "startTime": "0:00:04.16",
#                 "endTime": "0:00:14.52",
#                 "startSeconds": 4.2,
#                 "endSeconds": 14.5
#             }, {
#                 "confidence": 0,
#                 "startTime": "0:00:20.36",
#                 "endTime": "0:00:20.52",
#                 "startSeconds": 20.4,
#                 "endSeconds": 20.5
#             }, {
#                 "confidence": 0,
#                 "startTime": "0:00:26.28",
#                 "endTime": "0:00:28.52",
#                 "startSeconds": 26.3,
#                 "endSeconds": 28.5
#             }]
#         }],
#         "brands": [{
#             "referenceId": "Suncor_Energy",
#             "referenceUrl": "http://en.wikipedia.org/wiki/Suncor_Energy",
#             "confidence": 0.68,
#             "description": "Suncor Energy is a Canadian integrated energy company based in Calgary, Alberta. It specializes in production of synthetic crude from oil sands. Suncor ranks number 134 in the Forbes Global 2000 list.",
#             "seenDuration": 2,
#             "id": 1,
#             "name": "Suncor Energy",
#             "appearances": [{
#                 "startTime": "0:00:12",
#                 "endTime": "0:00:14.04",
#                 "startSeconds": 12,
#                 "endSeconds": 14
#             }]
#         }],
#         "namedLocations": [],
#         "namedPeople": [],
#         "statistics": {
#             "correspondenceCount": 0,
#             "speakerTalkToListenRatio": {
#                 "1": 1
#             },
#             "speakerLongestMonolog": {
#                 "1": 0
#             },
#             "speakerNumberOfFragments": {
#                 "1": 1
#             },
#             "speakerWordCount": {
#                 "1": 1
#             }
#         },
#         "topics": [{
#             "referenceUrl": null,
#             "iptcName": "science and technology",
#             "iabName": "Education",
#             "confidence": 0.7553,
#             "id": 1,
#             "name": "Education/Technology",
#             "appearances": [{
#                 "startTime": "0:00:25.4",
#                 "endTime": "0:00:25.52",
#                 "startSeconds": 25.4,
#                 "endSeconds": 25.5
#             }]
#         }]
#     },
#     "videos": [{
#         "accountId": "11958b28-3be9-4bf3-b1ac-e16e5ab4fdf2",
#         "id": "ukweptjw80",
#         "state": "Processed",
#         "moderationState": "OK",
#         "reviewState": "None",
#         "privacyMode": "Private",
#         "processingProgress": "100%",
#         "failureMessage": "",
#         "externalId": null,
#         "externalUrl": null,
#         "metadata": null,
#         "insights": {
#             "version": "1.0.0.0",
#             "duration": "0:00:28.565333",
#             "sourceLanguage": "en-US",
#             "sourceLanguages": ["en-US"],
#             "language": "en-US",
#             "languages": ["en-US"],
#             "transcript": [{
#                 "id": 1,
#                 "text": "None.",
#                 "confidence": 0.201,
#                 "speakerId": 1,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:25.4",
#                     "adjustedEnd": "0:00:25.52",
#                     "start": "0:00:25.4",
#                     "end": "0:00:25.52"
#                 }]
#             }],
#             "ocr": [{
#                 "id": 1,
#                 "text": "Who is responsible for",
#                 "confidence": 0.996,
#                 "left": 119,
#                 "top": 131,
#                 "width": 489,
#                 "height": 51,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:04.04",
#                     "start": "0:00:01",
#                     "end": "0:00:04.04"
#                 }]
#             }, {
#                 "id": 2,
#                 "text": "workplace health and safety?",
#                 "confidence": 0.9978,
#                 "left": 42,
#                 "top": 223,
#                 "width": 646,
#                 "height": 48,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:04.04",
#                     "start": "0:00:01",
#                     "end": "0:00:04.04"
#                 }]
#             }, {
#                 "id": 3,
#                 "text": "Your",
#                 "confidence": 0.996,
#                 "left": 83,
#                 "top": 96,
#                 "width": 116,
#                 "height": 39,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:06",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:06",
#                     "end": "0:00:06.04"
#                 }]
#             }, {
#                 "id": 4,
#                 "text": "employer",
#                 "confidence": 0.998,
#                 "left": 79,
#                 "top": 168,
#                 "width": 213,
#                 "height": 53,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:06",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:06",
#                     "end": "0:00:06.04"
#                 }]
#             }, {
#                 "id": 5,
#                 "text": "Your team",
#                 "confidence": 0.996,
#                 "left": 405,
#                 "top": 56,
#                 "width": 244,
#                 "height": 42,
#                 "angle": 1,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:08",
#                     "adjustedEnd": "0:00:09.04",
#                     "start": "0:00:08",
#                     "end": "0:00:09.04"
#                 }]
#             }, {
#                 "id": 6,
#                 "text": "Your colleagues",
#                 "confidence": 0.994,
#                 "left": 69,
#                 "top": 33,
#                 "width": 352,
#                 "height": 46,
#                 "angle": 1,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:11",
#                     "adjustedEnd": "0:00:11.04",
#                     "start": "0:00:11",
#                     "end": "0:00:11.04"
#                 }]
#             }, {
#                 "id": 7,
#                 "text": "PALVA",
#                 "confidence": 0.998,
#                 "left": 77,
#                 "top": 40,
#                 "width": 67,
#                 "height": 18,
#                 "angle": -1,
#                 "language": "fi-FI",
#                 "instances": [{
#                     "adjustedStart": "0:00:12",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:12",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 8,
#                 "text": "HELSINKI",
#                 "confidence": 0.991,
#                 "left": 78,
#                 "top": 66,
#                 "width": 68,
#                 "height": 13,
#                 "angle": -1,
#                 "language": "fi-FI",
#                 "instances": [{
#                     "adjustedStart": "0:00:12",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:12",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 9,
#                 "text": "SUNCOR",
#                 "confidence": 0.998,
#                 "left": 552,
#                 "top": 69,
#                 "width": 48,
#                 "height": 12,
#                 "angle": 15,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:12",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:12",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 10,
#                 "text": "You",
#                 "confidence": 0.997,
#                 "left": 126,
#                 "top": 260,
#                 "width": 167,
#                 "height": 68,
#                 "angle": 3,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:13",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:13",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 11,
#                 "text": "It is an employer's responsibility to",
#                 "confidence": 0.9967,
#                 "left": 148,
#                 "top": 91,
#                 "width": 451,
#                 "height": 31,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }]
#             }, {
#                 "id": 12,
#                 "text": "assess a worksite and identify",
#                 "confidence": 0.9962,
#                 "left": 146,
#                 "top": 135,
#                 "width": 380,
#                 "height": 28,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }]
#             }, {
#                 "id": 13,
#                 "text": "existing and potential hazards",
#                 "confidence": 0.9978,
#                 "left": 148,
#                 "top": 178,
#                 "width": 388,
#                 "height": 33,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }]
#             }, {
#                 "id": 14,
#                 "text": "before work begins.",
#                 "confidence": 0.9973,
#                 "left": 148,
#                 "top": 220,
#                 "width": 254,
#                 "height": 30,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }]
#             }, {
#                 "id": 15,
#                 "text": "(Occupational Health and Safety Act, Part 2, 7(1))",
#                 "confidence": 0.9945,
#                 "left": 149,
#                 "top": 280,
#                 "width": 385,
#                 "height": 21,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:15",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 16,
#                 "text": "Workers are required to identify and assess",
#                 "confidence": 0.9976,
#                 "left": 94,
#                 "top": 120,
#                 "width": 558,
#                 "height": 29,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 17,
#                 "text": "hazards. They must participate in the",
#                 "confidence": 0.9965,
#                 "left": 91,
#                 "top": 162,
#                 "width": 484,
#                 "height": 29,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 18,
#                 "text": "control or elimination of those hazards.",
#                 "confidence": 0.9973,
#                 "left": 95,
#                 "top": 206,
#                 "width": 512,
#                 "height": 29,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 19,
#                 "text": "We are all responsible for safety.",
#                 "confidence": 0.9965,
#                 "left": 106,
#                 "top": 185,
#                 "width": 509,
#                 "height": 31,
#                 "angle": 0,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:27",
#                     "adjustedEnd": "0:00:28.04",
#                     "start": "0:00:27",
#                     "end": "0:00:28.04"
#                 }]
#             }],
#             "keywords": [{
#                 "id": 1,
#                 "text": "hazards",
#                 "confidence": 0.6564,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }, {
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }, {
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 2,
#                 "text": "safety",
#                 "confidence": 0.6477,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:04.04",
#                     "start": "0:00:01",
#                     "end": "0:00:04.04"
#                 }, {
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:15",
#                     "end": "0:00:26.04"
#                 }, {
#                     "adjustedStart": "0:00:27",
#                     "adjustedEnd": "0:00:28.04",
#                     "start": "0:00:27",
#                     "end": "0:00:28.04"
#                 }]
#             }, {
#                 "id": 3,
#                 "text": "responsible",
#                 "confidence": 0.6211,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:04.04",
#                     "start": "0:00:01",
#                     "end": "0:00:04.04"
#                 }, {
#                     "adjustedStart": "0:00:27",
#                     "adjustedEnd": "0:00:28.04",
#                     "start": "0:00:27",
#                     "end": "0:00:28.04"
#                 }]
#             }, {
#                 "id": 4,
#                 "text": "employer",
#                 "confidence": 0.6211,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:06",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:06",
#                     "end": "0:00:06.04"
#                 }, {
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }]
#             }, {
#                 "id": 5,
#                 "text": "assess",
#                 "confidence": 0.6211,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }, {
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 6,
#                 "text": "identify",
#                 "confidence": 0.6211,
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:20.04",
#                     "start": "0:00:15",
#                     "end": "0:00:20.04"
#                 }, {
#                     "adjustedStart": "0:00:21",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:21",
#                     "end": "0:00:26.04"
#                 }]
#             }],
#             "topics": [{
#                 "id": 1,
#                 "name": "Technology",
#                 "referenceId": "Education/Technology",
#                 "referenceType": "VideoIndexer",
#                 "iptcName": "science and technology",
#                 "confidence": 0.7553,
#                 "iabName": "Education",
#                 "language": "en-US",
#                 "instances": [{
#                     "adjustedStart": "0:00:25.4",
#                     "adjustedEnd": "0:00:25.52",
#                     "start": "0:00:25.4",
#                     "end": "0:00:25.52"
#                 }]
#             }],
#             "labels": [{
#                 "id": 1,
#                 "name": "text",
#                 "referenceId": "communication/writing/text",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9587,
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:04.04",
#                     "start": "0:00:01",
#                     "end": "0:00:04.04"
#                 }, {
#                     "confidence": 0.9991,
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:26.04",
#                     "start": "0:00:15",
#                     "end": "0:00:26.04"
#                 }]
#             }, {
#                 "id": 2,
#                 "name": "font",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9554,
#                     "adjustedStart": "0:00:01",
#                     "adjustedEnd": "0:00:03.04",
#                     "start": "0:00:01",
#                     "end": "0:00:03.04"
#                 }, {
#                     "confidence": 0.9527,
#                     "adjustedStart": "0:00:15",
#                     "adjustedEnd": "0:00:25.04",
#                     "start": "0:00:15",
#                     "end": "0:00:25.04"
#                 }]
#             }, {
#                 "id": 3,
#                 "name": "human face",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9966,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:05",
#                     "end": "0:00:06.04"
#                 }, {
#                     "confidence": 0.9969,
#                     "adjustedStart": "0:00:10",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:10",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 4,
#                 "name": "person",
#                 "referenceId": "person",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9888,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:05",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 5,
#                 "name": "tie",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9818,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:05",
#                     "end": "0:00:06.04"
#                 }]
#             }, {
#                 "id": 6,
#                 "name": "necktie",
#                 "referenceId": "consumer goods/clothing/necktie",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9762,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:05.04",
#                     "start": "0:00:05",
#                     "end": "0:00:05.04"
#                 }]
#             }, {
#                 "id": 7,
#                 "name": "man",
#                 "referenceId": "person/man",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9757,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:05.04",
#                     "start": "0:00:05",
#                     "end": "0:00:05.04"
#                 }]
#             }, {
#                 "id": 8,
#                 "name": "formal wear",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9614,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:05.04",
#                     "start": "0:00:05",
#                     "end": "0:00:05.04"
#                 }]
#             }, {
#                 "id": 9,
#                 "name": "clothing",
#                 "referenceId": "consumer goods/clothing",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9683,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:05",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 10,
#                 "name": "shirt",
#                 "referenceId": "consumer goods/clothing/shirt",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9556,
#                     "adjustedStart": "0:00:05",
#                     "adjustedEnd": "0:00:05.04",
#                     "start": "0:00:05",
#                     "end": "0:00:05.04"
#                 }]
#             }, {
#                 "id": 11,
#                 "name": "businessperson",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9513,
#                     "adjustedStart": "0:00:06",
#                     "adjustedEnd": "0:00:06.04",
#                     "start": "0:00:06",
#                     "end": "0:00:06.04"
#                 }]
#             }, {
#                 "id": 12,
#                 "name": "sky",
#                 "referenceId": "atmosphere/sky",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.992,
#                     "adjustedStart": "0:00:07",
#                     "adjustedEnd": "0:00:09.04",
#                     "start": "0:00:07",
#                     "end": "0:00:09.04"
#                 }]
#             }, {
#                 "id": 13,
#                 "name": "outdoor",
#                 "language": "en-US",
#                 "instances": [{
#                     "confidence": 0.9929,
#                     "adjustedStart": "0:00:07",
#                     "adjustedEnd": "0:00:09.04",
#                     "start": "0:00:07",
#                     "end": "0:00:09.04"
#                 }, {
#                     "confidence": 0.9621,
#                     "adjustedStart": "0:00:12",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:12",
#                     "end": "0:00:14.04"
#                 }]
#             }],
#             "scenes": [{
#                 "id": 1,
#                 "instances": [{
#                     "adjustedStart": "0:00:00",
#                     "adjustedEnd": "0:00:04.24",
#                     "start": "0:00:00",
#                     "end": "0:00:04.24"
#                 }]
#             }, {
#                 "id": 2,
#                 "instances": [{
#                     "adjustedStart": "0:00:04.24",
#                     "adjustedEnd": "0:00:06.44",
#                     "start": "0:00:04.24",
#                     "end": "0:00:06.44"
#                 }]
#             }, {
#                 "id": 3,
#                 "instances": [{
#                     "adjustedStart": "0:00:06.44",
#                     "adjustedEnd": "0:00:09.04",
#                     "start": "0:00:06.44",
#                     "end": "0:00:09.04"
#                 }]
#             }, {
#                 "id": 4,
#                 "instances": [{
#                     "adjustedStart": "0:00:09.04",
#                     "adjustedEnd": "0:00:11.48",
#                     "start": "0:00:09.04",
#                     "end": "0:00:11.48"
#                 }]
#             }, {
#                 "id": 5,
#                 "instances": [{
#                     "adjustedStart": "0:00:11.48",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:11.48",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 6,
#                 "instances": [{
#                     "adjustedStart": "0:00:14.04",
#                     "adjustedEnd": "0:00:28.52",
#                     "start": "0:00:14.04",
#                     "end": "0:00:28.52"
#                 }]
#             }],
#             "shots": [{
#                 "id": 1,
#                 "keyFrames": [{
#                     "id": 1,
#                     "instances": [{
#                         "thumbnailId": "689a744f-852e-4075-a442-5e9dd5c7b6f0",
#                         "adjustedStart": "0:00:00.2",
#                         "adjustedEnd": "0:00:00.24",
#                         "start": "0:00:00.2",
#                         "end": "0:00:00.24"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:00",
#                     "adjustedEnd": "0:00:04.24",
#                     "start": "0:00:00",
#                     "end": "0:00:04.24"
#                 }]
#             }, {
#                 "id": 2,
#                 "tags": ["CloseUp", "RightFace"],
#                 "keyFrames": [{
#                     "id": 2,
#                     "instances": [{
#                         "thumbnailId": "f94eeb43-ef90-4061-a187-d13e65fcd797",
#                         "adjustedStart": "0:00:04.56",
#                         "adjustedEnd": "0:00:04.6",
#                         "start": "0:00:04.56",
#                         "end": "0:00:04.6"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:04.24",
#                     "adjustedEnd": "0:00:06.44",
#                     "start": "0:00:04.24",
#                     "end": "0:00:06.44"
#                 }]
#             }, {
#                 "id": 3,
#                 "tags": ["CloseUp", "RightFace", "Wide"],
#                 "keyFrames": [{
#                     "id": 3,
#                     "instances": [{
#                         "thumbnailId": "805a2997-4674-4338-9d56-4a3dcfc807f7",
#                         "adjustedStart": "0:00:06.56",
#                         "adjustedEnd": "0:00:06.6",
#                         "start": "0:00:06.56",
#                         "end": "0:00:06.6"
#                     }]
#                 }, {
#                     "id": 4,
#                     "instances": [{
#                         "thumbnailId": "37ac4ed4-232a-49fe-b2bc-b8b096977242",
#                         "adjustedStart": "0:00:07",
#                         "adjustedEnd": "0:00:07.04",
#                         "start": "0:00:07",
#                         "end": "0:00:07.04"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:06.44",
#                     "adjustedEnd": "0:00:09.04",
#                     "start": "0:00:06.44",
#                     "end": "0:00:09.04"
#                 }]
#             }, {
#                 "id": 4,
#                 "tags": ["Wide", "CloseUp", "Medium"],
#                 "keyFrames": [{
#                     "id": 5,
#                     "instances": [{
#                         "thumbnailId": "5c4fe4d1-1b76-4a62-8c43-0528d939797a",
#                         "adjustedStart": "0:00:09.16",
#                         "adjustedEnd": "0:00:09.2",
#                         "start": "0:00:09.16",
#                         "end": "0:00:09.2"
#                     }]
#                 }, {
#                     "id": 6,
#                     "instances": [{
#                         "thumbnailId": "fe836b55-f1eb-4ee7-bc06-1fe50bc7811e",
#                         "adjustedStart": "0:00:09.52",
#                         "adjustedEnd": "0:00:09.56",
#                         "start": "0:00:09.52",
#                         "end": "0:00:09.56"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:09.04",
#                     "adjustedEnd": "0:00:11.48",
#                     "start": "0:00:09.04",
#                     "end": "0:00:11.48"
#                 }]
#             }, {
#                 "id": 5,
#                 "tags": ["CloseUp", "RightFace"],
#                 "keyFrames": [{
#                     "id": 7,
#                     "instances": [{
#                         "thumbnailId": "a6b17d1b-5d44-4965-8309-81634394f515",
#                         "adjustedStart": "0:00:11.6",
#                         "adjustedEnd": "0:00:11.64",
#                         "start": "0:00:11.6",
#                         "end": "0:00:11.64"
#                     }]
#                 }, {
#                     "id": 8,
#                     "instances": [{
#                         "thumbnailId": "5137a4be-d524-4ccd-aae4-e3696f5058bc",
#                         "adjustedStart": "0:00:11.84",
#                         "adjustedEnd": "0:00:11.88",
#                         "start": "0:00:11.84",
#                         "end": "0:00:11.88"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:11.48",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:11.48",
#                     "end": "0:00:14.04"
#                 }]
#             }, {
#                 "id": 6,
#                 "tags": ["CloseUp", "RightFace"],
#                 "keyFrames": [{
#                     "id": 9,
#                     "instances": [{
#                         "thumbnailId": "bc273aa3-d186-42a5-b394-101b67749983",
#                         "adjustedStart": "0:00:14.16",
#                         "adjustedEnd": "0:00:14.2",
#                         "start": "0:00:14.16",
#                         "end": "0:00:14.2"
#                     }]
#                 }, {
#                     "id": 10,
#                     "instances": [{
#                         "thumbnailId": "e4da1f6e-f929-4f97-b3a4-c5425e3293d7",
#                         "adjustedStart": "0:00:14.32",
#                         "adjustedEnd": "0:00:14.36",
#                         "start": "0:00:14.32",
#                         "end": "0:00:14.36"
#                     }]
#                 }],
#                 "instances": [{
#                     "adjustedStart": "0:00:14.04",
#                     "adjustedEnd": "0:00:28.52",
#                     "start": "0:00:14.04",
#                     "end": "0:00:28.52"
#                 }]
#             }],
#             "brands": [{
#                 "id": 1,
#                 "referenceType": "Wiki",
#                 "name": "Suncor Energy",
#                 "referenceId": "Suncor_Energy",
#                 "referenceUrl": "http://en.wikipedia.org/wiki/Suncor_Energy",
#                 "description": "Suncor Energy is a Canadian integrated energy company based in Calgary, Alberta. It specializes in production of synthetic crude from oil sands. Suncor ranks number 134 in the Forbes Global 2000 list.",
#                 "tags": [],
#                 "confidence": 0.68,
#                 "isCustom": false,
#                 "instances": [{
#                     "brandType": "Ocr",
#                     "instanceSource": "Ocr",
#                     "adjustedStart": "0:00:12",
#                     "adjustedEnd": "0:00:14.04",
#                     "start": "0:00:12",
#                     "end": "0:00:14.04"
#                 }]
#             }],
#             "detectedObjects": [{
#                 "id": 1,
#                 "type": "Necktie",
#                 "thumbnailId": "1de1538b-6334-4416-a91a-a7fd9f037142",
#                 "displayName": "necktie",
#                 "wikiDataId": "Q44416",
#                 "instances": [{
#                     "confidence": 0.881,
#                     "adjustedStart": "0:00:04.32",
#                     "adjustedEnd": "0:00:06.68",
#                     "start": "0:00:04.32",
#                     "end": "0:00:06.68"
#                 }]
#             }],
#             "sentiments": [{
#                 "id": 1,
#                 "averageScore": 0.5,
#                 "sentimentType": "Neutral",
#                 "instances": [{
#                     "adjustedStart": "0:00:00",
#                     "adjustedEnd": "0:00:28.565333",
#                     "start": "0:00:00",
#                     "end": "0:00:28.565333"
#                 }]
#             }],
#             "blocks": [{
#                 "id": 0,
#                 "instances": [{
#                     "adjustedStart": "0:00:00",
#                     "adjustedEnd": "0:00:28.565333",
#                     "start": "0:00:00",
#                     "end": "0:00:28.565333"
#                 }]
#             }],
#             "framePatterns": [{
#                 "id": 1,
#                 "patternType": "Black",
#                 "confidence": 1,
#                 "displayName": null,
#                 "instances": [{
#                     "adjustedStart": "0:00:00",
#                     "adjustedEnd": "0:00:00.24",
#                     "start": "0:00:00",
#                     "end": "0:00:00.24"
#                 }, {
#                     "adjustedStart": "0:00:04.16",
#                     "adjustedEnd": "0:00:04.28",
#                     "start": "0:00:04.16",
#                     "end": "0:00:04.28"
#                 }, {
#                     "adjustedStart": "0:00:06.68",
#                     "adjustedEnd": "0:00:06.72",
#                     "start": "0:00:06.68",
#                     "end": "0:00:06.72"
#                 }, {
#                     "adjustedStart": "0:00:09.24",
#                     "adjustedEnd": "0:00:09.28",
#                     "start": "0:00:09.24",
#                     "end": "0:00:09.28"
#                 }, {
#                     "adjustedStart": "0:00:11.64",
#                     "adjustedEnd": "0:00:11.68",
#                     "start": "0:00:11.64",
#                     "end": "0:00:11.68"
#                 }, {
#                     "adjustedStart": "0:00:14.4",
#                     "adjustedEnd": "0:00:14.52",
#                     "start": "0:00:14.4",
#                     "end": "0:00:14.52"
#                 }, {
#                     "adjustedStart": "0:00:20.36",
#                     "adjustedEnd": "0:00:20.52",
#                     "start": "0:00:20.36",
#                     "end": "0:00:20.52"
#                 }, {
#                     "adjustedStart": "0:00:26.28",
#                     "adjustedEnd": "0:00:28.52",
#                     "start": "0:00:26.28",
#                     "end": "0:00:28.52"
#                 }]
#             }],
#             "speakers": [{
#                 "id": 1,
#                 "name": "Speaker #1",
#                 "instances": [{
#                     "adjustedStart": "0:00:25.4",
#                     "adjustedEnd": "0:00:25.52",
#                     "start": "0:00:25.4",
#                     "end": "0:00:25.52"
#                 }]
#             }],
#             "textualContentModeration": {
#                 "id": 0,
#                 "bannedWordsCount": 0,
#                 "bannedWordsRatio": 0,
#                 "instances": []
#             },
#             "statistics": {
#                 "correspondenceCount": 0,
#                 "speakerTalkToListenRatio": {
#                     "1": 1
#                 },
#                 "speakerLongestMonolog": {
#                     "1": 0
#                 },
#                 "speakerNumberOfFragments": {
#                     "1": 1
#                 },
#                 "speakerWordCount": {
#                     "1": 1
#                 }
#             }
#         },
#         "thumbnailId": "4f090ee3-375e-4ad1-8e74-e458a68a1c08",
#         "width": 724,
#         "height": 406,
#         "detectSourceLanguage": false,
#         "languageAutoDetectMode": "None",
#         "sourceLanguage": "en-US",
#         "sourceLanguages": ["en-US"],
#         "language": "en-US",
#         "languages": ["en-US"],
#         "indexingPreset": "Default",
#         "streamingPreset": "Default",
#         "linguisticModelId": "00000000-0000-0000-0000-000000000000",
#         "personModelId": "00000000-0000-0000-0000-000000000000",
#         "logoGroupId": null,
#         "isAdult": false,
#         "excludedAIs": [],
#         "isSearchable": true,
#         "publishedUrl": "https://api.videoindexer.ai/internals/eastus2/Accounts/11958b28-3be9-4bf3-b1ac-e16e5ab4fdf2/Videos/ukweptjw80/streaming-manifest/manifest.m3u8",
#         "publishedProxyUrl": null,
#         "viewToken": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJWZXJzaW9uIjoiMi4wLjAuMCIsIktleVZlcnNpb24iOiI3NTExMjE1MGMzNDg0ZjI1ODdhNGFiMWE2OTMyMjE1OCIsIkFjY291bnRJZCI6IjExOTU4YjI4LTNiZTktNGJmMy1iMWFjLWUxNmU1YWI0ZmRmMiIsIkFjY291bnRUeXBlIjoiQ2xhc3NpYyIsIlZpZGVvSWQiOiJ1a3dlcHRqdzgwIiwiUGVybWlzc2lvbiI6IlJlc3RyaWN0ZWRWaWV3ZXIiLCJFeHRlcm5hbFVzZXJJZCI6IjZDNDgxMTUyMkQ2RTRGMDdCNTQ4NjQ1MkU4ODJGRjA5IiwiVXNlclR5cGUiOiJNaWNyb3NvZnRDb3JwQWFkIiwiSXNzdWVyTG9jYXRpb24iOiJlYXN0dXMyIiwibmJmIjoxNzQ3ODQ4NDEyLCJleHAiOjE3NDc4NTIzMTIsImlzcyI6Imh0dHBzOi8vYXBpLnZpZGVvaW5kZXhlci5haS8iLCJhdWQiOiJodHRwczovL2FwaS52aWRlb2luZGV4ZXIuYWkvIn0.S8Hs3phDvZP0gKwPd8tdCwzvwcshWDCqQrzTDwXMGWUw8mQE4JjKtIYofQI63nGHseXqrOrg5N7EyTMpdsRy8E4-V5LoFdCWYVxJoKmQszKSfXErVNbFKfeqCx6NCHD7Rajf4OMKCgGi74lB7zPzyapP8JmeITnWbuaWfS5JJKCB0iPFTXBIgA-rlg8OQL9jyC-Qfj90DH1cTGW0z3aASuctVnISG0IS9ZkQ_NvdgL2ZlyApg7OtQzh27LOWxGJ-wFQvsv7DgkUDEMRwKCfMqwZzS_YohGic73Up7HOrk6HzUDAuaEgOmtKk5uDstAlU7Osg7-fOx9aXdxhcYf-HJQ"
#     }],
#     "videosRanges": [{
#         "videoId": "ukweptjw80",
#         "range": {
#             "start": "0:00:00",
#             "end": "0:00:28.565333"
#         }
#     }]
# }