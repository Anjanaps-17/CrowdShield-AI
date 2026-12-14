
import os
import shutil
import subprocess
from uuid import uuid4

from werkzeug.utils import secure_filename


UPLOAD_FOLDER = os.path.join(
    os.path.dirname(
        os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )
    ),
    "uploads",
)

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov"}


def process_uploaded_video(video):
    original_filename = video.filename or ""
    safe_filename = secure_filename(original_filename)

    if not safe_filename:
        raise ValueError("Invalid filename")

    extension = os.path.splitext(safe_filename)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported video format")

    # Generate unique filenames to prevent collisions.
    filename = f"{uuid4().hex}{extension}"

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    file_path = os.path.join(UPLOAD_FOLDER, filename)

    playback_filename = (
        f"{os.path.splitext(filename)[0]}_playback.mp4"
    )
    playback_path = os.path.join(
        UPLOAD_FOLDER,
        playback_filename,
    )

    # Save the original video without modifying it.
    video.save(file_path)

    return {
        "message": "Video uploaded successfully.",
        "filename": filename,
        "original_filename": safe_filename,
        "file_path": file_path,
        "playback_filename": playback_filename,
        "playback_path": playback_path,
        "status": "Saved",
    }


def get_ffmpeg_path():
    # First, check whether FFmpeg is available on PATH.
    ffmpeg_path = shutil.which("ffmpeg")

    if ffmpeg_path:
        return ffmpeg_path

    # Fallback to the verified WinGet installation location.
    local_app_data = os.environ.get("LOCALAPPDATA", "")

    if local_app_data:
        candidate = os.path.join(
            local_app_data,
            "Microsoft",
            "WinGet",
            "Packages",
            "Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe",
            "ffmpeg-9.0.2-full_build-shared",
            "bin",
            "ffmpeg.exe",
        )

        if os.path.isfile(candidate):
            return candidate

    raise RuntimeError(
        "FFmpeg executable not found. Check the installation "
        "and Windows PATH."
    )


def convert_video_for_browser(file_path, playback_path):
    if not os.path.isfile(file_path):
        raise FileNotFoundError(
            f"Original video not found: {file_path}"
        )

    ffmpeg_path = get_ffmpeg_path()

    os.makedirs(
        os.path.dirname(playback_path),
        exist_ok=True,
    )

    command = [
        ffmpeg_path,
        "-y",
        "-i", file_path,
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        playback_path,
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            "Video conversion exceeded the 5-minute time limit."
        ) from error

    if (
        result.returncode != 0
        or not os.path.isfile(playback_path)
        or os.path.getsize(playback_path) == 0
    ):
        details = (result.stderr or "No FFmpeg error details")[-2000:]

        raise RuntimeError(
            f"Video conversion failed: {details}"
        )

    return playback_path
