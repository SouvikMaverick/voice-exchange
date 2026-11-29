/** Grab a few representative frames in the browser so the server never needs FFmpeg. */
export async function extractFrames(file: File, count = 3): Promise<{ frames: Blob[]; duration: number }> {
  const url = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.muted = true;
  video.preload = "metadata";
  video.src = url;
  try {
    await new Promise<void>((res, rej) => {
      video.onloadedmetadata = () => res();
      video.onerror = () => rej(new Error("This video format cannot be previewed in your browser."));
    });
    const duration = video.duration;
    const frames: Blob[] = [];
    if (Number.isFinite(duration) && duration > 0) {
      const canvas = document.createElement("canvas");
      const scale = Math.min(1, 640 / (video.videoWidth || 640));
      canvas.width = Math.round((video.videoWidth || 640) * scale);
      canvas.height = Math.round((video.videoHeight || 360) * scale);
      for (const at of Array.from({ length: count }, (_, i) => (i + 0.5) / count)) {
        await new Promise<void>((res) => {
          video.onseeked = () => res();
          video.currentTime = duration * at;
        });
        canvas.getContext("2d")!.drawImage(video, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/jpeg", 0.8));
        if (blob) frames.push(blob);
      }
    }
    return { frames, duration: Number.isFinite(duration) ? duration : 0 };
  } finally {
    URL.revokeObjectURL(url);
  }
}
