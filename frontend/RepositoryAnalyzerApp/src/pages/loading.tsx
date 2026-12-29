import "../App.css";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { JobId } from "../config/types";

export function Loading() {
  const navigate = useNavigate();
  const { job } = useLocation().state as { job: JobId };
  const jobId = job.job_id;
  const githubUrl = job.github_url;
  const [jobStatus, setJobStatus] = useState<{
    status: string;
    stage?: string;
  } | null>(null);

  useEffect(() => {
    let isMounted = true;
    let timeoutId: ReturnType<typeof setTimeout>;
    const fetchJobStatus = async (jobId: string) => {
      try {
        const response = await fetch("http://127.0.0.1:8000/jobs/" + jobId, {
          method: "GET",
          headers: {
            "Content-Type": "application/json",
          },
        });

        const data = await response.json();
        if (!isMounted) return;
        setJobStatus(data);
        if (data.status === "failed") return;
        if (data.status === "completed") {
          navigate("/chat", {
            state: { job: { job_id: jobId, github_url: githubUrl } },
          });
        }
      } catch (error) {
        console.error("Error fetching job status:", error);
      }

      if (isMounted) {
        timeoutId = setTimeout(() => fetchJobStatus(jobId), 200);
      }
    };

    fetchJobStatus(jobId);

    return () => {
      isMounted = false;
      clearTimeout(timeoutId);
    };
  }, [jobId]);

  return (
    <div className="loading-container">
      <h1>Loading...</h1>
      <p>Please wait while we process your request.</p>
      <p>Status: {jobStatus?.status ?? "Checking..."}</p>
      <p>Stage: {jobStatus?.stage ?? "-"}</p>
    </div>
  );
}
