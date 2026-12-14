from threading import Lock

latest_video_result = None

video_jobs = {}

_jobs_lock = Lock()


def save_latest_result(result):
    global latest_video_result

    latest_video_result = result


def get_latest_result():
    return latest_video_result


def create_video_job(job_id, filename):
    with _jobs_lock:
        video_jobs[job_id] = {
            "job_id": job_id,
            "filename": filename,
            "status": "Processing",
            "progress": 0,
            "result": None,
            "error": None,
        }


def update_video_job(job_id, **updates):
    with _jobs_lock:
        if job_id in video_jobs:
            video_jobs[job_id].update(updates)


def get_video_job(job_id):
    with _jobs_lock:
        job = video_jobs.get(job_id)

        return job.copy() if job else None