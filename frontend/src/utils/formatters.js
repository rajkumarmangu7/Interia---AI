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

export function formatINR(amount) {
  const num = Number(amount);
  if (!Number.isFinite(num)) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(num);
}

export function formatBudgetTier(tier) {
  const map = {
    ultra_budget: 'Ultra-Budget',
    economy: 'Economy',
    mid_range: 'Mid-Range',
    premium: 'Premium',
  };
  return map[tier] || (tier ? String(tier).replace(/_/g, ' ') : '—');
}

export function formatCategoryLabel(category) {
  const map = {
    furniture: 'Furniture & Storage',
    materials: 'Materials, Curtains & Furnishings',
    painting_and_wall_treatments: 'Painting & Wall Treatments',
    flooring: 'Flooring',
    lighting: 'Lighting',
    labour: 'Labour & Installation',
    other_expenses: 'Other Necessary Expenses',
    contingency: 'Contingency Reserve',
  };
  return map[category] || (category ? String(category).replace(/_/g, ' ') : 'Other');
}

export function formatBudgetStatus(status) {
  const map = {
    within_budget: { label: 'Within Budget', cls: 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]' },
    revised_to_fit: { label: 'Revised to Fit Budget', cls: 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]' },
    insufficient_budget: { label: 'Insufficient Budget', cls: 'bg-[#F7EAEA] border-[#D39B9B] text-[#7F1D1D]' },
  };
  return map[status] || { label: status || 'Pending', cls: 'bg-[#E1E0DD] border-[#C7C5C0] text-[#464543]' };
}

export function validateRoomImageFile(file) {
  if (!file) return 'Please select an image file.';
  const allowedExts = ['.jpg', '.jpeg', '.png', '.webp'];
  const allowedMimes = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
  const nameLower = (file.name || '').toLowerCase();
  const hasValidExt = allowedExts.some((ext) => nameLower.endsWith(ext));
  const hasValidMime = !file.type || allowedMimes.includes(file.type.toLowerCase());
  if (!hasValidExt || !hasValidMime) {
    return 'Unsupported file type. Upload a JPG, JPEG, PNG, or WEBP room photograph.';
  }
  const maxBytes = 10 * 1024 * 1024;
  if (file.size > maxBytes) {
    return `File is too large (${formatBytes(file.size)}). Maximum allowed size is 10 MB.`;
  }
  return null;
}
