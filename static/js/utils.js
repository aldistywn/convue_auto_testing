/**
 * ConVue Test Engine - Utility Functions
 * Common utilities for API calls, data formatting, and UI helpers
 */

class APIClient {
    constructor(baseURL = '/api') {
        this.baseURL = baseURL;
        this.timeout = 30000; // 30 seconds
    }

    async request(endpoint, options = {}) {
        const url = `${this.baseURL}${endpoint}`;
        const config = {
            method: options.method || 'GET',
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            timeout: this.timeout,
            ...options
        };

        if (options.body && typeof options.body === 'object') {
            config.body = JSON.stringify(options.body);
        }

        try {
            const response = await fetch(url, config);
            const data = await response.json();
            
            if (!response.ok && !data.success) {
                throw new Error(data.error || `HTTP ${response.status}`);
            }
            
            return data;
        } catch (error) {
            console.error(`API Error [${endpoint}]:`, error);
            throw error;
        }
    }

    // Recording endpoints
    async startRecording(url, name, description = '') {
        return this.request('/recording/start', {
            method: 'POST',
            body: { url, name, description }
        });
    }

    async stopRecording(sessionId) {
        return this.request('/recording/stop', {
            method: 'POST',
            body: { session_id: sessionId }
        });
    }

    async getSessions() {
        return this.request('/recording/sessions');
    }

    // Snapshot endpoints
    async getSnapshots(sessionId) {
        return this.request(`/snapshots/${sessionId}`);
    }

    async deleteSnapshot(snapshotId) {
        return this.request(`/snapshot/${snapshotId}`, {
            method: 'DELETE'
        });
    }

    // Generation endpoints
    async generateTests(sessionId, options = {}) {
        return this.request('/generate/test-cases', {
            method: 'POST',
            body: {
                session_id: sessionId,
                options
            }
        });
    }

    async getGeneratedTests(suiteId) {
        return this.request(`/generated-tests/${suiteId}`);
    }

    async getAllGeneratedTests() {
        return this.request('/generated-tests');
    }

    // Health check
    async checkHealth() {
        return this.request('/health');
    }
}

// Global API client instance
const apiClient = new APIClient();

/**
 * Formatting utilities
 */
class Formatter {
    static formatDate(date) {
        if (typeof date === 'string') {
            date = new Date(date);
        }
        return date.toLocaleString();
    }

    static formatTime(ms) {
        const seconds = Math.floor(ms / 1000);
        const minutes = Math.floor(seconds / 60);
        const hours = Math.floor(minutes / 60);

        if (hours > 0) {
            return `${hours}h ${minutes % 60}m`;
        }
        if (minutes > 0) {
            return `${minutes}m ${seconds % 60}s`;
        }
        return `${seconds}s`;
    }

    static formatBytes(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
    }

    static truncate(text, maxLength = 100) {
        if (text.length <= maxLength) return text;
        return text.substring(0, maxLength) + '...';
    }

    static escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    static highlightJSON(json) {
        if (typeof json !== 'string') {
            json = JSON.stringify(json, null, 2);
        }
        return json
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g, function(match) {
                let cls = 'number';
                if (/^"/.test(match)) {
                    if (/:$/.test(match)) {
                        cls = 'key';
                    } else {
                        cls = 'string';
                    }
                } else if (/true|false/.test(match)) {
                    cls = 'boolean';
                } else if (/null/.test(match)) {
                    cls = 'null';
                }
                return '<span class="' + cls + '">' + match + '</span>';
            });
    }
}

/**
 * Storage utilities
 */
class StorageManager {
    static set(key, value) {
        try {
            localStorage.setItem(key, JSON.stringify(value));
        } catch (e) {
            console.error('Storage error:', e);
        }
    }

    static get(key, defaultValue = null) {
        try {
            const item = localStorage.getItem(key);
            return item ? JSON.parse(item) : defaultValue;
        } catch (e) {
            console.error('Storage error:', e);
            return defaultValue;
        }
    }

    static remove(key) {
        try {
            localStorage.removeItem(key);
        } catch (e) {
            console.error('Storage error:', e);
        }
    }

    static clear() {
        try {
            localStorage.clear();
        } catch (e) {
            console.error('Storage error:', e);
        }
    }

    static setSession(key, value) {
        try {
            sessionStorage.setItem(key, JSON.stringify(value));
        } catch (e) {
            console.error('Session storage error:', e);
        }
    }

    static getSession(key, defaultValue = null) {
        try {
            const item = sessionStorage.getItem(key);
            return item ? JSON.parse(item) : defaultValue;
        } catch (e) {
            console.error('Session storage error:', e);
            return defaultValue;
        }
    }
}

/**
 * DOM utilities
 */
class DOMHelper {
    static byId(id) {
        return document.getElementById(id);
    }

    static query(selector) {
        return document.querySelector(selector);
    }

    static queryAll(selector) {
        return document.querySelectorAll(selector);
    }

    static create(tag, className = '', innerHTML = '') {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (innerHTML) element.innerHTML = innerHTML;
        return element;
    }

    static hide(element) {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.style.display = 'none';
    }

    static show(element, display = 'block') {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.style.display = display;
    }

    static toggle(element) {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.style.display = element.style.display === 'none' ? 'block' : 'none';
    }

    static addClass(element, className) {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.classList.add(className);
    }

    static removeClass(element, className) {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.classList.remove(className);
    }

    static hasClass(element, className) {
        if (typeof element === 'string') element = this.byId(element);
        return element ? element.classList.contains(className) : false;
    }

    static toggleClass(element, className) {
        if (typeof element === 'string') element = this.byId(element);
        if (element) element.classList.toggle(className);
    }
}

/**
 * Validation utilities
 */
class Validator {
    static isValidURL(url) {
        try {
            new URL(url);
            return true;
        } catch {
            return false;
        }
    }

    static isValidEmail(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }

    static isNotEmpty(value) {
        return value && value.trim().length > 0;
    }

    static isNumber(value) {
        return !isNaN(value) && isFinite(value);
    }

    static minLength(value, length) {
        return value.length >= length;
    }

    static maxLength(value, length) {
        return value.length <= length;
    }
}

/**
 * Event utilities
 */
class EventManager {
    static debounce(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    }

    static throttle(func, limit) {
        let inThrottle;
        return function(...args) {
            if (!inThrottle) {
                func.apply(this, args);
                inThrottle = true;
                setTimeout(() => inThrottle = false, limit);
            }
        };
    }

    static once(element, event, handler) {
        element.addEventListener(event, function wrapper(...args) {
            handler.apply(this, args);
            element.removeEventListener(event, wrapper);
        });
    }
}

/**
 * Notification utilities
 */
class NotificationManager {
    static success(message, duration = 3000) {
        this._show(message, 'success', duration);
    }

    static error(message, duration = 4000) {
        this._show(message, 'danger', duration);
    }

    static warning(message, duration = 3500) {
        this._show(message, 'warning', duration);
    }

    static info(message, duration = 3000) {
        this._show(message, 'info', duration);
    }

    static _show(message, type, duration) {
        const container = document.getElementById('toastContainer') || this._createContainer();
        const toast = document.createElement('div');
        toast.className = `toast bg-${type}`;
        toast.innerHTML = `<div class="toast-body">${message}</div>`;
        container.appendChild(toast);

        setTimeout(() => toast.remove(), duration);
    }

    static _createContainer() {
        const container = document.createElement('div');
        container.id = 'toastContainer';
        container.className = 'toast-container';
        document.body.appendChild(container);
        return container;
    }
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        APIClient,
        Formatter,
        StorageManager,
        DOMHelper,
        Validator,
        EventManager,
        NotificationManager
    };
}
