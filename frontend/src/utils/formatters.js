import { API_BASE_URL } from '../api/client';

/**
 * Resolve media URLs returned by the FastAPI backend or stored as relative paths.
 */
export function resolveMediaUrl(urlOrPath) {
  if (!urlOrPath) return '';
  if (urlOrPath.startsWith('http://') || urlOrPath.startsWith('https://') || urlOrPath.startsWith('data:')) {
    return urlOrPath;
  }
  const clean = urlOrPath.replace(/^\/+/, '');
  const base = API_BASE_URL || '';
  if (clean.startsWith('media/')) {
    return `${base}/${clean}`;
  }
  if (clean.startsWith('uploads/')) {
    return `${base}/media/uploads/${clean.slice('uploads/'.length)}`;
  }
  if (clean.startsWith('reference_images/')) {
    return `${base}/media/reference_images/${clean.slice('reference_images/'.length)}`;
  }
  return `${base}/${clean}`;
}

export function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDate(isoString) {
  if (!isoString) return '—';
  try {
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

export function formatDateTime(isoString) {
  if (!isoString) return '—';
  try {
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

export function formatApiError(err) {
  if (!err) return 'An unexpected error occurred.';
  if (Array.isArray(err.details) && err.details.length > 0) {
    const first = err.details[0];
    if (first?.field && first?.message) {
      return `${err.message} (${first.field}: ${first.message})`;
    }
  }
  return err.message || 'An unexpected error occurred.';
}
