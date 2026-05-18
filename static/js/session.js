/**
 * ConVue Test Engine - Session Manager
 * Handles session tracking, display, and lifecycle
 */

class SessionManager {
    constructor() {
        this.sessions = [];
        this.currentSession = null;
        this.refreshInterval = null;
    }

    /**
     * Load all sessions
     */
    async loadSessions() {
        try {
            const response = await apiClient.getSessions();
            
            if (response.success) {
                this.sessions = response.sessions;
                this._dispatch('sessionsLoaded', { sessions: this.sessions });
                return this.sessions;
            }
            
            return [];
        } catch (error) {
            console.error('Error loading sessions:', error);
            this._dispatch('sessionsError', { error });
            return [];
        }
    }

    /**
     * Get a specific session
     */
    getSession(sessionId) {
        return this.sessions.find(s => s.session_id === sessionId);
    }

    /**
     * Get all active sessions
     */
    getActiveSessions() {
        return this.sessions.filter(s => s.status === 'recording');
    }

    /**
     * Get all completed sessions
     */
    getCompletedSessions() {
        return this.sessions.filter(s => s.status !== 'recording');
    }

    /**
     * Set current session
     */
    setCurrentSession(sessionId) {
        this.currentSession = this.getSession(sessionId);
        this._dispatch('sessionSelected', { session: this.currentSession });
    }

    /**
     * Format session for display
     */
    formatSession(session) {
        return {
            ...session,
            displayName: session.name || 'Unnamed Session',
            displayStatus: session.status ? session.status.charAt(0).toUpperCase() + session.status.slice(1) : 'Unknown',
            displayCreated: Formatter.formatDate(session.created),
            displayDuration: session.ended ? Formatter.formatTime(new Date(session.ended) - new Date(session.created)) : 'Recording...',
            snapshotCount: session.snapshots || 0
        };
    }

    /**
     * Generate HTML for session list item
     */
    renderSessionItem(session) {
        const formatted = this.formatSession(session);
        const statusClass = session.status === 'recording' ? 'danger' : 'success';
        const statusIcon = session.status === 'recording' ? 'circle' : 'check-circle';

        return `
            <div class="session-item" onclick="sessionManager.selectSession('${session.session_id}')">
                <div>
                    <div class="fw-bold">${Formatter.escapeHtml(formatted.displayName)}</div>
                    <small class="text-muted">${Formatter.escapeHtml(session.url || 'N/A')}</small>
                    <div class="mt-2">
                        <span class="badge bg-${statusClass}">
                            <i class="fas fa-${statusIcon}"></i> ${formatted.displayStatus}
                        </span>
                        <span class="badge bg-secondary">${formatted.snapshotCount} snapshots</span>
                    </div>
                </div>
                <div>
                    <a href="/snapshots?session=${session.session_id}" class="btn btn-sm btn-outline-primary">
                        <i class="fas fa-eye"></i> View
                    </a>
                </div>
            </div>
        `;
    }

    /**
     * Render sessions to a container
     */
    renderToElement(containerId, sessions = null) {
        const container = DOMHelper.byId(containerId);
        if (!container) return;

        sessions = sessions || this.sessions;

        if (sessions.length === 0) {
            container.innerHTML = `
                <div class="text-center text-muted py-5">
                    <i class="fas fa-inbox fa-2x mb-2"></i>
                    <p>No sessions yet. <a href="/recorder">Start recording</a> to create a session.</p>
                </div>
            `;
            return;
        }

        container.innerHTML = sessions.map(s => this.renderSessionItem(s)).join('');
    }

    /**
     * Auto-refresh sessions
     */
    startAutoRefresh(interval = 3000) {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }

        this.refreshInterval = setInterval(() => {
            this.loadSessions();
        }, interval);
    }

    /**
     * Stop auto-refresh
     */
    stopAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }

    /**
     * Select a session for viewing
     */
    async selectSession(sessionId) {
        this.setCurrentSession(sessionId);
        return this.currentSession;
    }

    /**
     * Get session statistics
     */
    getStatistics() {
        const total = this.sessions.length;
        const active = this.getActiveSessions().length;
        const completed = this.getCompletedSessions().length;
        const totalSnapshots = this.sessions.reduce((sum, s) => sum + (s.snapshots || 0), 0);

        return {
            total,
            active,
            completed,
            totalSnapshots,
            averageSnapshotsPerSession: total > 0 ? Math.round(totalSnapshots / total) : 0
        };
    }

    /**
     * Dispatch custom event
     */
    _dispatch(eventName, detail) {
        window.dispatchEvent(new CustomEvent(`session:${eventName}`, { detail }));
    }

    /**
     * Listen for session events
     */
    on(eventName, handler) {
        window.addEventListener(`session:${eventName}`, handler);
    }

    /**
     * Remove event listener
     */
    off(eventName, handler) {
        window.removeEventListener(`session:${eventName}`, handler);
    }
}

// Global session manager instance
const sessionManager = new SessionManager();

// Auto-initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    sessionManager.loadSessions();
    sessionManager.startAutoRefresh(3000);
});
