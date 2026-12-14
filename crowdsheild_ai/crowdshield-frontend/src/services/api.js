const API_BASE_URL = "http://localhost:5000";

export async function getCameras() {
    try {
        const response = await fetch(`${API_BASE_URL}/cameras`);

        if (!response.ok) {
            throw new Error("Failed to fetch camera data");
        }

        return await response.json();
    } catch (error) {
        console.error("API Error:", error);
        return null;
    }
}

export function uploadVideo(file, onProgress) {
    return new Promise((resolve, reject) => {
        const formData = new FormData();
        formData.append("video", file);

        const xhr = new XMLHttpRequest();

        xhr.open("POST", `${API_BASE_URL}/upload-video`);

        xhr.upload.addEventListener("progress", (event) => {
            if (event.lengthComputable && onProgress) {
                const progress = Math.round(
                    (event.loaded / event.total) * 100
                );

                onProgress(progress);
            }
        });

        xhr.onload = () => {
            let data;

            try {
                data = JSON.parse(xhr.responseText);
            } catch {
                reject(new Error("Invalid server response"));
                return;
            }

            if (xhr.status < 200 || xhr.status >= 300) {
                reject(
                    new Error(
                        data.error || data.message || "Video upload failed"
                    )
                );
                return;
            }

            resolve(data);
        };

        xhr.onerror = () => {
            reject(new Error("Network error while uploading video"));
        };

        xhr.onabort = () => {
            reject(new Error("Video upload was cancelled"));
        };

        xhr.send(formData);
    });
}

export async function getVideoStatus(jobId) {
    const response = await fetch(
        `${API_BASE_URL}/video-status/${jobId}`
    );

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            data.error || "Unable to retrieve video processing status"
        );
    }

    return data;
}