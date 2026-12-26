import { apiRequest } from './client';

export const systemApi = {
  getRoot: () => apiRequest('/', { auth: false }),
  getHealth: () => apiRequest('/health', { auth: false }),
};

export const authApi = {
  register: (payload) => apiRequest('/api/auth/register', { method: 'POST', body: payload, auth: false }),
  login: (payload) => apiRequest('/api/auth/login', { method: 'POST', body: payload, auth: false }),
  me: () => apiRequest('/api/auth/me'),
  logout: () => apiRequest('/api/auth/logout', { method: 'POST' }),
};

export const usersApi = {
  getProfile: () => apiRequest('/api/users/me'),
  updateProfile: (payload) => apiRequest('/api/users/me', { method: 'PUT', body: payload }),
};

export const uploadsApi = {
  uploadRoomImage: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return apiRequest('/api/uploads/room-image', {
      method: 'POST',
      body: formData,
      isFormData: true,
    });
  },
  listUploads: () => apiRequest('/api/uploads'),
  getUpload: (imageId) => apiRequest(`/api/uploads/${encodeURIComponent(imageId)}`),
  deleteUpload: (imageId) =>
    apiRequest(`/api/uploads/${encodeURIComponent(imageId)}`, { method: 'DELETE' }),
};

export const analysisApi = {
  analyzeRoom: (payload) => apiRequest('/api/analysis/room', { method: 'POST', body: payload }),
};

export const recommendationsApi = {
  generate: (payload) => apiRequest('/api/design/recommendations', { method: 'POST', body: payload }),
};

export const budgetApi = {
  estimate: (payload) => apiRequest('/api/design/estimate-budget', { method: 'POST', body: payload }),
};

export const pricingApi = {
  getStatus: () => apiRequest('/api/pricing/status'),
  research: (payload) => apiRequest('/api/pricing/research', { method: 'POST', body: payload }),
  getRecords: (city) =>
    apiRequest(`/api/pricing/records?city=${encodeURIComponent(city)}`),
};

export const similarityApi = {
  search: (payload) => apiRequest('/api/similarity/search', { method: 'POST', body: payload }),
  reindex: () => apiRequest('/api/similarity/reindex', { method: 'POST' }),
};

export const imageGenApi = {
  getStatus: () => apiRequest('/api/design/generate-image/status'),
  generateRedesign: (payload) => apiRequest('/api/design/generate-image', { method: 'POST', body: payload }),
};

export const designsApi = {
  list: () => apiRequest('/api/designs'),
  get: (designId) => apiRequest(`/api/designs/${encodeURIComponent(designId)}`),
  create: (payload) => apiRequest('/api/designs', { method: 'POST', body: payload }),
  update: (designId, payload) =>
    apiRequest(`/api/designs/${encodeURIComponent(designId)}`, { method: 'PUT', body: payload }),
  remove: (designId) =>
    apiRequest(`/api/designs/${encodeURIComponent(designId)}`, { method: 'DELETE' }),
};
