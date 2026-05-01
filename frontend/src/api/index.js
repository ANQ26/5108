const API_BASE = '/api/v1';

class ApiService {
    constructor() {
        this.baseUrl = API_BASE;
    }

    getAuthHeader() {
        const token = localStorage.getItem('auth_token');
        if (token) {
            return { 'Authorization': `Bearer ${token}` };
        }
        return {};
    }

    async request(url, options = {}) {
        const fullUrl = `${this.baseUrl}${url}`;
        
        const config = {
            headers: {
                'Content-Type': 'application/json',
                ...this.getAuthHeader(),
                ...options.headers
            },
            ...options
        };

        if (options.body && !(options.body instanceof FormData)) {
            config.body = JSON.stringify(options.body);
        }

        try {
            const response = await fetch(fullUrl, config);
            
            if (response.status === 401) {
                localStorage.removeItem('auth_token');
                localStorage.removeItem('current_user');
                window.dispatchEvent(new CustomEvent('auth:logout'));
                throw new Error('Unauthorized');
            }

            const data = await response.json();
            
            if (!response.ok) {
                const error = new Error(data.error?.message || 'Request failed');
                error.data = data;
                error.status = response.status;
                throw error;
            }

            return data;
        } catch (error) {
            if (error.message !== 'Unauthorized') {
                console.error('API Error:', error);
            }
            throw error;
        }
    }

    async get(url) {
        return this.request(url, { method: 'GET' });
    }

    async post(url, body) {
        return this.request(url, { method: 'POST', body });
    }

    async put(url, body) {
        return this.request(url, { method: 'PUT', body });
    }

    async delete(url) {
        return this.request(url, { method: 'DELETE' });
    }

    async upload(url, formData) {
        return this.request(url, {
            method: 'POST',
            body: formData,
            headers: {}
        });
    }
}

class AuthApi extends ApiService {
    async register(data) {
        return this.post('/auth/register', data);
    }

    async login(data) {
        return this.post('/auth/login', data);
    }

    async logout() {
        return this.post('/auth/logout', {});
    }

    async getCurrentUser() {
        return this.get('/auth/me');
    }

    async updateProfile(data) {
        return this.put('/auth/me', data);
    }

    async changePassword(data) {
        return this.post('/auth/change-password', data);
    }
}

class TasksApi extends ApiService {
    async getList(params = {}) {
        const query = new URLSearchParams();
        Object.entries(params).forEach(([key, value]) => {
            if (value !== undefined && value !== null) {
                query.append(key, value);
            }
        });
        const queryString = query.toString();
        return this.get(`/tasks${queryString ? `?${queryString}` : ''}`);
    }

    async getById(taskId) {
        return this.get(`/tasks/${taskId}`);
    }

    async create(data) {
        return this.post('/tasks', data);
    }

    async update(taskId, data) {
        return this.put(`/tasks/${taskId}`, data);
    }

    async delete(taskId, permanent = false) {
        return this.delete(`/tasks/${taskId}?permanent=${permanent}`);
    }

    async start(taskId) {
        return this.post(`/tasks/${taskId}/start`, {});
    }

    async cancel(taskId) {
        return this.post(`/tasks/${taskId}/cancel`, {});
    }

    async retry(taskId) {
        return this.post(`/tasks/${taskId}/retry`, {});
    }

    async getProgress(taskId) {
        return this.get(`/tasks/${taskId}/progress`);
    }

    async getStats() {
        return this.get('/tasks/stats/overview');
    }

    async getHistory(params = {}) {
        const query = new URLSearchParams();
        Object.entries(params).forEach(([key, value]) => {
            if (value !== undefined && value !== null) {
                query.append(key, value);
            }
        });
        const queryString = query.toString();
        return this.get(`/tasks/history${queryString ? `?${queryString}` : ''}`);
    }

    async createBatch(data) {
        return this.post('/tasks/batch', data);
    }

    async deleteBatch(taskIds, permanent = false) {
        const ids = taskIds.join(',');
        return this.delete(`/tasks?task_ids=${ids}&permanent=${permanent}`);
    }
}

class FilesApi extends ApiService {
    async getList(params = {}) {
        const query = new URLSearchParams();
        Object.entries(params).forEach(([key, value]) => {
            if (value !== undefined && value !== null) {
                query.append(key, value);
            }
        });
        const queryString = query.toString();
        return this.get(`/files${queryString ? `?${queryString}` : ''}`);
    }

    async getById(fileId) {
        return this.get(`/files/${fileId}`);
    }

    async upload(file, description = null) {
        const formData = new FormData();
        formData.append('file', file);
        if (description) {
            formData.append('description', description);
        }
        return this.upload('/files/upload', formData);
    }

    async update(fileId, data) {
        return this.put(`/files/${fileId}`, data);
    }

    async delete(fileId, permanent = false) {
        return this.delete(`/files/${fileId}?permanent=${permanent}`);
    }

    async scan(fileId) {
        return this.post(`/files/${fileId}/scan`, {});
    }

    async deleteBatch(fileIds, permanent = false) {
        const ids = fileIds.join(',');
        return this.delete(`/files?file_ids=${ids}&permanent=${permanent}`);
    }
}

class VideosApi extends ApiService {
    async generate(data) {
        return this.post('/videos/generate', data);
    }

    async getStatus(taskId) {
        return this.get(`/videos/${taskId}`);
    }

    async getList(params = {}) {
        const query = new URLSearchParams();
        Object.entries(params).forEach(([key, value]) => {
            if (value !== undefined && value !== null) {
                query.append(key, value);
            }
        });
        const queryString = query.toString();
        return this.get(`/videos${queryString ? `?${queryString}` : ''}`);
    }

    async previewTimeline(data) {
        return this.post('/videos/preview/timeline', data);
    }

    async delete(taskId) {
        return this.delete(`/videos/${taskId}`);
    }

    getDownloadUrl(taskId) {
        return `${this.baseUrl}/videos/${taskId}/download`;
    }

    getStreamUrl(taskId) {
        return `${this.baseUrl}/videos/${taskId}/stream`;
    }
}

const api = {
    auth: new AuthApi(),
    tasks: new TasksApi(),
    files: new FilesApi(),
    videos: new VideosApi()
};

export default api;
