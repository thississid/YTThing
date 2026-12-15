import json
from io import BytesIO
from zipfile import ZipFile

MATCHED_CHANNEL = "UC" + "A" * 22
OTHER_CHANNEL = "UC" + "B" * 22
HISTORY_PATH = "Takeout/YouTube and YouTube Music/history/watch-history.json"


def watch(video, time, *channels):
    return {
        "titleUrl": f"https://www.youtube.com/watch?v={video}",
        "time": time,
        "subtitles": [{"url": f"https://www.youtube.com/channel/{channel}"} for channel in channels],
    }


def takeout_zip(entries, path=HISTORY_PATH):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(path, json.dumps(entries))
    return output.getvalue()


def synthetic_exports():
    first = [
        watch("video000001", "2025-02-01T12:00:00Z", MATCHED_CHANNEL),
        watch("video000002", "2025-02-02T12:00:00Z"),
    ]
    overlap = [
        watch("video000001", "2025-02-01T17:30:00+05:30", MATCHED_CHANNEL),
        watch("video000001", "2025-03-01T12:00:00Z", MATCHED_CHANNEL),
        watch("video000003", "2025-04-01T12:00:00Z", MATCHED_CHANNEL, OTHER_CHANNEL),
    ]
    return takeout_zip(first), takeout_zip(overlap), takeout_zip([], "Takeout/other.json")
