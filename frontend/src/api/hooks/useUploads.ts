import { apiClient, IS_DEMO_MODE, uploadFileToSignedUrl } from '@/api/client';

export type UploadBucket = 'ngo-verification' | 'distribution-evidence';

/**
 * Two-step private upload:
 * 1. Ask the backend for a short-lived signed upload URL.
 * 2. PUT the file bytes to that URL (skipped in demo mode).
 * Returns the registered file_id for the document or evidence payload.
 */
export async function uploadPrivateFile(bucket: UploadBucket, file: File): Promise<string> {
  const contentType = file.type || 'application/octet-stream';
  const signed = await apiClient.requestSignedUpload({
    bucket,
    filename: file.name,
    content_type: contentType,
    size_bytes: file.size,
  });

  if (!IS_DEMO_MODE) {
    await uploadFileToSignedUrl(signed.upload_url, file, contentType);
  }

  return signed.file_id;
}

/** Opens a short-lived signed download URL for a private file. */
export async function openPrivateFile(fileId: string): Promise<void> {
  const { download_url } = await apiClient.getFileDownloadUrl(fileId);
  window.open(download_url, '_blank', 'noopener,noreferrer');
}
