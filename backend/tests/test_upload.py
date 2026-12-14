import io
from unittest.mock import patch

from werkzeug.datastructures import FileStorage

from app import create_app
from app.services.upload_service import process_uploaded_video


def setup_client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_upload_without_video():
    client = setup_client()

    response = client.post("/upload-video")

    assert response.status_code == 400
    assert response.get_json()["error"] == "No video uploaded"


def test_upload_with_empty_filename():
    client = setup_client()

    response = client.post(
        "/upload-video",
        data={"video": (io.BytesIO(b""), "")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "No video selected"


def test_upload_with_unsupported_extension():
    client = setup_client()

    response = client.post(
        "/upload-video",
        data={"video": (io.BytesIO(b"test"), "document.txt")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "Unsupported video format"


@patch("app.routes.upload.Thread")
@patch("app.routes.upload.convert_video_for_browser")
@patch("app.routes.upload.process_video")
@patch("app.routes.upload.process_uploaded_video")
def test_upload_accepts_mp4_extension(
    mock_upload,
    mock_process,
    mock_convert,
    mock_thread,
):
    client = setup_client()

    mock_upload.return_value = {
        "filename": "abc123.mp4",
        "original_filename": "sample.mp4",
        "file_path": "fake_video.mp4",
        "playback_path": "fake_video_playback.mp4",
        "playback_filename": "fake_video_playback.mp4",
    }

    response = client.post(
        "/upload-video",
        data={"video": (io.BytesIO(b"fake video"), "sample.mp4")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 202

    data = response.get_json()

    assert data["message"] == (
        "Video uploaded successfully. AI processing started."
    )
    assert data["job_id"]
    assert data["filename"] == "abc123.mp4"
    assert data["original_filename"] == "sample.mp4"
    assert data["original_video_url"] == "/videos/abc123.mp4"
    assert data["status"] == "Processing"

    mock_upload.assert_called_once()
    mock_thread.assert_called_once()
    mock_thread.return_value.start.assert_called_once()

    mock_process.assert_not_called()
    mock_convert.assert_not_called()


def test_upload_service_rejects_invalid_filename():
    video = FileStorage(
        stream=io.BytesIO(b"fake video"),
        filename="",
    )

    try:
        process_uploaded_video(video)
        assert False, "Expected ValueError for invalid filename"
    except ValueError as error:
        assert str(error) == "Invalid filename"


def test_upload_service_rejects_unsupported_extension():
    video = FileStorage(
        stream=io.BytesIO(b"not a video"),
        filename="document.txt",
    )

    try:
        process_uploaded_video(video)
        assert False, "Expected ValueError for unsupported extension"
    except ValueError as error:
        assert str(error) == "Unsupported video format"


@patch("app.services.upload_service.uuid4")
def test_upload_service_uses_generated_filename(mock_uuid, tmp_path):
    mock_uuid.return_value.hex = "abc123"

    video = FileStorage(
        stream=io.BytesIO(b"fake video"),
        filename="../../sample.mp4",
    )

    with patch(
        "app.services.upload_service.UPLOAD_FOLDER",
        str(tmp_path),
    ):
        result = process_uploaded_video(video)

    assert result["filename"] == "abc123.mp4"
    assert result["original_filename"] == "sample.mp4"
    assert result["file_path"] == str(tmp_path / "abc123.mp4")
    assert (tmp_path / "abc123.mp4").exists()


def test_oversized_request_returns_json_error():
    app = create_app()
    app.config["TESTING"] = True
    app.config["MAX_CONTENT_LENGTH"] = 100

    client = app.test_client()

    response = client.post(
        "/upload-video",
        data={"video": (io.BytesIO(b"x" * 200), "sample.mp4")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 413
    assert response.is_json
    assert response.get_json()["error"] == (
        "Uploaded request exceeds the configured limit of 100 bytes"
    )


@patch("app.routes.upload.process_uploaded_video")
def test_upload_save_failure_returns_json_error(mock_upload):
    client = setup_client()
    mock_upload.side_effect = OSError("Disk is unavailable")

    response = client.post(
        "/upload-video",
        data={"video": (io.BytesIO(b"fake video"), "sample.mp4")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 500
    assert response.is_json
    assert response.get_json()["error"] == (
        "Unable to save the uploaded video"
    )


@patch("app.routes.upload.update_video_job")
@patch("app.routes.upload.process_video")
def test_ai_processing_failure_updates_job_status(
    mock_process,
    mock_update,
):
    from app.routes.upload import process_video_in_background

    mock_process.side_effect = RuntimeError("AI processing failed")

    process_video_in_background(
        "test-job-123",
        "fake_video.mp4",
        "fake_video_playback.mp4",
    )

    assert mock_process.call_count == 1
    mock_process.assert_called_once_with("fake_video.mp4")

    # The background worker should mark the job as failed.
    final_update = mock_update.call_args

    assert final_update.args[0] == "test-job-123"
    assert final_update.kwargs["status"] == "Failed"
    assert final_update.kwargs["error"] == "AI processing failed"