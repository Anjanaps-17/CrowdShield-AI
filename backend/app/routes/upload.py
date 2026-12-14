import os
import logging
import mimetypes
from threading import Thread
from uuid import uuid4

from flask import Blueprint, jsonify, request, send_from_directory

from app.services.upload_service import (
    UPLOAD_FOLDER,
    process_uploaded_video,
    convert_video_for_browser,
)

from app.services.ai_service import process_video

from app.services.latest_result import (
    create_video_job,
    update_video_job,
)

upload_bp = Blueprint("upload", __name__)
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov"}


def process_video_in_background(job_id, file_path, playback_path):

    try:
        update_video_job(
            job_id,
            status="Processing",
            message="AI analysis started",
        )

        ai_result = process_video(file_path)

        if ai_result.get("status") != "success":
            raise RuntimeError(
                ai_result.get("message", "AI analysis failed")
            )

        update_video_job(
            job_id,
            progress=90,
            message="Preparing video for playback",
        )

        convert_video_for_browser(
            ai_result["annotated_video_path"],
            playback_path,
        )

        ai_result.pop("annotated_video_path", None)

        playback_filename = os.path.basename(playback_path)

        update_video_job(
            job_id,
            status="Completed",
            progress=100,
            message="Video analysis completed successfully",
            result=ai_result,
            playback_url=f"/videos/{playback_filename}",
        )

        logger.info("Video job %s completed", job_id)

    except Exception as error:

        logger.exception(
            "Background video processing failed for job %s",
            job_id,
        )

        update_video_job(
            job_id,
            status="Failed",
            message="Video processing failed",
            error=str(error),
        )


@upload_bp.route("/upload-video", methods=["POST"])
def upload_video():

    if "video" not in request.files:
        return jsonify({"error": "No video uploaded"}), 400

    video = request.files["video"]

    if not video.filename:
        return jsonify({"error": "No video selected"}), 400

    file_extension = os.path.splitext(video.filename)[1].lower()

    if file_extension not in ALLOWED_EXTENSIONS:
        return jsonify({"error": "Unsupported video format"}), 400

    try:
        data = process_uploaded_video(video)

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    except Exception:
        logger.exception("Failed to save uploaded video")

        return jsonify({
            "error": "Unable to save the uploaded video"
        }), 500

    job_id = uuid4().hex

    create_video_job(
        job_id,
        data["original_filename"],
    )

    worker = Thread(
        target=process_video_in_background,
        args=(
            job_id,
            data["file_path"],
            data["playback_path"],
        ),
        daemon=True,
    )

    worker.start()

    return jsonify({
        "message": "Video uploaded successfully. AI processing started.",
        "job_id": job_id,
        "filename": data["filename"],
        "original_filename": data["original_filename"],
        "original_video_url": f"/videos/{data['filename']}",
        "status": "Processing",
    }), 202


@upload_bp.route("/video-status/<job_id>", methods=["GET"])
def video_status(job_id):

    from app.services.latest_result import get_video_job

    job = get_video_job(job_id)

    if job is None:
        return jsonify({
            "error": "Video processing job not found"
        }), 404

    return jsonify(job), 200


@upload_bp.route("/videos/<path:filename>", methods=["GET"])
def serve_video(filename):

    mimetype = mimetypes.guess_type(filename)[0]

    return send_from_directory(
        UPLOAD_FOLDER,
        filename,
        mimetype=mimetype,
        conditional=True,
    )