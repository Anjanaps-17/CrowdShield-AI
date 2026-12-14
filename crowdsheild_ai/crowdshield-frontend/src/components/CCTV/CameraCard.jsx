import { useEffect, useRef, useState } from "react";
import styles from "./CCTV.module.css";
import {
  uploadVideo,
  getVideoStatus,
} from "../../services/api";

const API_BASE_URL = "http://localhost:5000";

const delay = (ms) =>
  new Promise((resolve) => setTimeout(resolve, ms));

function getPlaybackUrl(path) {
  if (!path) return "";

  if (/^https?:\/\//i.test(path)) {
    return path;
  }

  return `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

function CameraCard({ camera, onClick }) {
  const [videoSrc, setVideoSrc] = useState("");
  const [videoName, setVideoName] = useState("");
  const [videoError, setVideoError] = useState("");
  const [isExpanded, setIsExpanded] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [processingMessage, setProcessingMessage] = useState("");
  const [aiResult, setAiResult] = useState(null);

  const videoInputRef = useRef(null);
  const uploadRequestRef = useRef(0);

  const hasAnalysis = aiResult?.status === "success";

  const riskLabel = hasAnalysis
    ? String(aiResult.risk_level ?? "Unavailable").toUpperCase()
    : "NOT ANALYZED";

  const crowdCount =
    hasAnalysis && typeof aiResult.crowd_count === "number"
      ? aiResult.crowd_count
      : null;

  const handleVideoUpload = async (event) => {
    const input = event.target;
    const file = input.files?.[0];

    if (!file) return;

    const isVideo =
      file.type.startsWith("video/") ||
      /\.(mp4|webm|ogg|mov|m4v|avi)$/i.test(file.name);

    if (!isVideo) {
      setVideoError("Please select a valid video file.");
      input.value = "";
      return;
    }

    const requestId = ++uploadRequestRef.current;

    setVideoName(file.name);
    setVideoError("");
    setAiResult(null);
    setUploadProgress(0);
    setProcessingMessage("Uploading video...");
    setIsProcessing(true);

    try {
      // Upload the video and track actual upload progress.
      const result = await uploadVideo(file, (progress) => {
        if (requestId === uploadRequestRef.current) {
          setUploadProgress(progress);
        }
      });

      if (requestId !== uploadRequestRef.current) return;

      console.log("Backend upload response:", result);

      if (!result?.job_id) {
        throw new Error("The backend did not return a processing job ID.");
      }

      // Show the original video while AI analysis runs.
      if (result.original_video_url) {
        setVideoSrc(getPlaybackUrl(result.original_video_url));
      }

      setProcessingMessage("Video uploaded. AI analysis started...");

      // Poll the backend until processing finishes.
      while (requestId === uploadRequestRef.current) {
        await delay(1000);

        const job = await getVideoStatus(result.job_id);

        if (requestId !== uploadRequestRef.current) return;

        setProcessingMessage(
          job.message || "AI analysis in progress..."
        );

        if (job.status === "Completed") {
          if (
            !job.result ||
            job.result.status !== "success" ||
            typeof job.result.crowd_count !== "number"
          ) {
            throw new Error("AI analysis returned an invalid result.");
          }

          if (!job.playback_url) {
            throw new Error(
              "Analysis completed, but the playback video is unavailable."
            );
          }

          setVideoSrc(getPlaybackUrl(job.playback_url));
          setAiResult(job.result);
          setProcessingMessage("Analysis completed.");

          break;
        }

        if (job.status === "Failed") {
          throw new Error(
            job.error || "Video analysis failed."
          );
        }
      }
    } catch (error) {
      if (requestId !== uploadRequestRef.current) return;

      console.error("Video upload or analysis error:", error);

      setVideoError(
        error.message || "Could not upload or analyze the video."
      );
    } finally {
      if (requestId === uploadRequestRef.current) {
        setIsProcessing(false);
      }

      input.value = "";
    }
  };

  useEffect(() => {
    return () => {
      uploadRequestRef.current += 1;
    };
  }, []);

  const stopCardClick = (event) => {
    event.stopPropagation();
  };

  const renderVideo = (expanded = false) => {
    if (!videoSrc) {
      return (
        <div
          className={
            expanded
              ? styles.expandedPlaceholder
              : styles.videoPlaceholder
          }
        >
          <div className={styles.cameraIcon}>▣</div>
          <span>No video uploaded</span>
          <small>
            Upload a video to analyze this camera feed.
          </small>
        </div>
      );
    }

    return (
      <video
        key={videoSrc}
        className={
          expanded ? styles.expandedVideo : styles.videoPlayer
        }
        src={videoSrc}
        controls
        playsInline
        preload="metadata"
        onClick={stopCardClick}
        onError={() => {
          setVideoError(
            "Video playback failed. Check that the backend playback URL is accessible."
          );
        }}
      />
    );
  };

  return (
    <>
      <div
        className={`${styles.cameraCard} ${
          styles[camera.status] || ""
        }`}
        onClick={onClick}
      >
        <div className={styles.videoArea}>
          <div className={styles.liveBadge}>
            <span />
            {isProcessing
              ? "ANALYZING"
              : hasAnalysis
                ? "AI ANALYZED"
                : videoSrc
                  ? "VIDEO READY"
                  : "NO FEED"}
          </div>

          <div className={styles.cameraNumber}>
            {camera.name}
          </div>

          {renderVideo()}

          <input
            ref={videoInputRef}
            type="file"
            accept="video/*,.mp4,.webm,.ogg,.mov,.m4v,.avi"
            className={styles.videoUploadInput}
            onChange={handleVideoUpload}
            onClick={stopCardClick}
          />

          <div className={styles.videoActions}>
            <button
              type="button"
              className={styles.uploadVideoButton}
              disabled={isProcessing}
              onClick={(event) => {
                stopCardClick(event);
                videoInputRef.current?.click();
              }}
            >
              {isProcessing
                ? "Processing..."
                : videoSrc
                  ? "Replace Video"
                  : "Upload Video"}
            </button>
          </div>

          {isProcessing && (
            <div role="status">
              <p>{processingMessage}</p>

              {uploadProgress < 100 ? (
                <>
                  <progress
                    value={uploadProgress}
                    max="100"
                  />
                  <span>
                    Upload progress: {uploadProgress}%
                  </span>
                </>
              ) : (
                <p>Upload complete. Processing video with AI...</p>
              )}
            </div>
          )}

          {videoError && (
            <div className={styles.videoError} role="alert">
              {videoError}
            </div>
          )}

          {hasAnalysis && (
            <div onClick={stopCardClick}>
              <strong>AI Analysis Results</strong>

              <p>Crowd count: {aiResult.crowd_count}</p>
              <p>Density: {aiResult.density ?? "Unavailable"}</p>
              <p>Risk level: {riskLabel}</p>

              {aiResult.frames_processed != null && (
                <p>
                  Frames processed: {aiResult.frames_processed}
                </p>
              )}

              {aiResult.peak_crowd_count != null && (
                <p>
                  Peak crowd count: {aiResult.peak_crowd_count}
                </p>
              )}

              {aiResult.message && <p>{aiResult.message}</p>}
            </div>
          )}

          <button
            type="button"
            className={styles.expandIcon}
            aria-label={`Expand ${camera.name}`}
            onClick={(event) => {
              stopCardClick(event);
              setIsExpanded(true);
            }}
          >
            ⛶
          </button>
        </div>

        <div className={styles.cameraInfo}>
          <div>
            <strong>{camera.location}</strong>
            <span>{camera.name}</span>

            {videoName && (
              <span className={styles.videoFileName}>
                {videoName}
              </span>
            )}
          </div>

          <div className={styles.cameraStatus}>
            <span className={styles.statusDot} />

            <div>
              <strong>{riskLabel}</strong>

              <span>
                {crowdCount !== null
                  ? `${crowdCount.toLocaleString()} people`
                  : "No analysis yet"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {isExpanded && (
        <div
          className={styles.expandedOverlay}
          onClick={() => setIsExpanded(false)}
        >
          <div
            className={styles.expandedCard}
            onClick={stopCardClick}
          >
            <div className={styles.expandedHeader}>
              <div>
                <strong>{camera.name}</strong>
                <span>{camera.location}</span>
              </div>

              <button
                type="button"
                className={styles.expandedCloseButton}
                aria-label="Close expanded camera"
                onClick={() => setIsExpanded(false)}
              >
                ×
              </button>
            </div>

            {renderVideo(true)}

            <div className={styles.expandedInfo}>
              <span>
                Risk: <strong>{riskLabel}</strong>
              </span>

              <span>
                Crowd count:{" "}
                <strong>
                  {crowdCount !== null
                    ? crowdCount.toLocaleString()
                    : "Unavailable"}
                </strong>
              </span>

              {hasAnalysis && (
                <span>
                  Density:{" "}
                  <strong>
                    {aiResult.density ?? "Unavailable"}
                  </strong>
                </span>
              )}

              {isProcessing && (
                <span>{processingMessage}</span>
              )}
            </div>

            {videoError && (
              <div className={styles.videoError} role="alert">
                {videoError}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}

export default CameraCard;