/**
 * ConVue Test Engine - Recorder Module
 * Handles recording workflows, snapshots capture, and session management
 */

class RecorderManager {
    constructor() {
        this.currentSession = null;
        this.recordingStartTime = null;
        this.timerInterval = null;
        this.isRecording = false;
        this.snapshotCount = 0;
    }

    /**
     * Start a new recording session
     */
    async start(url, name, description = '') {
        // Validate inputs
        if (!Validator.isValidURL(url)) {
            throw new Error('Invalid URL provided');
        }
        if (!Validator.isNotEmpty(name)) {
            throw new Error('Session name is required');
        }

        try {
            const response = await apiClient.startRecording(url, name, description);
            
            if (!response.success) {
                throw new Error(response.error || 'Failed to start recording');
            }

            this.currentSession = response.session_id;
            this.isRecording = true;
            this.recordingStartTime = new Date();
            this.snapshotCount = 0;

            // Start timer
            this._startTimer();

            // Dispatch event
            this._dispatch('recordingStarted', { session_id: this.currentSession });

            return response;
        } catch (error) {
            console.error('Error starting recording:', error);
            throw error;
        }
    }

    /**
     * Stop the current recording session
     */
    async stop() {
        if (!this.currentSession) {
            throw new Error('No recording session active');
        }

        try {
            const response = await apiClient.stopRecording(this.currentSession);
            
            if (!response.success) {
                throw new Error(response.error || 'Failed to stop recording');
            }

            this.isRecording = false;
            this._stopTimer();

            // Dispatch event
            this._dispatch('recordingStopped', {
                session_id: this.currentSession,
                snapshot_count: response.snapshot_count
            });

            const sessionId = this.currentSession;
            this.currentSession = null;

            return response;
        } catch (error) {
            console.error('Error stopping recording:', error);
            throw error;
        }
    }

    /**
     * Get active sessions
     */
    async getSessions() {
        try {
            const response = await apiClient.getSessions();
            return response.success ? response.sessions : [];
        } catch (error) {
            console.error('Error getting sessions:', error);
            return [];
        }
    }

    /**
     * Get snapshots for a session
     */
    async getSnapshots(sessionId) {
        try {
            const response = await apiClient.getSnapshots(sessionId);
            return response.success ? response.snapshots : [];
        } catch (error) {
            console.error('Error getting snapshots:', error);
            return [];
        }
    }

    /**
     * Delete a snapshot
     */
    async deleteSnapshot(snapshotId) {
        try {
            const response = await apiClient.deleteSnapshot(snapshotId);
            
            if (response.success) {
                this._dispatch('snapshotDeleted', { snapshot_id: snapshotId });
            }
            
            return response;
        } catch (error) {
            console.error('Error deleting snapshot:', error);
            throw error;
        }
    }

    /**
     * Get current session status
     */
    getStatus() {
        return {
            isRecording: this.isRecording,
            sessionId: this.currentSession,
            startTime: this.recordingStartTime,
            elapsedTime: this.isRecording ? new Date() - this.recordingStartTime : null,
            snapshotCount: this.snapshotCount
        };
    }

    /**
     * Load active session on page load
     */
    async loadActiveSession() {
        try {
            const sessions = await this.getSessions();
            const activeSessions = sessions.filter(s => s.status === 'recording');
            
            if (activeSessions.length > 0) {
                const session = activeSessions[0];
                this.currentSession = session.session_id;
                this.isRecording = true;
                this.recordingStartTime = new Date(session.created);
                this.snapshotCount = session.snapshots;
                
                this._startTimer();
                this._dispatch('sessionLoaded', { session: session });
            }

            return activeSessions.length > 0;
        } catch (error) {
            console.error('Error loading active session:', error);
            return false;
        }
    }

    /**
     * Poll for new snapshots
     */
    async pollSnapshots(callback, interval = 2000) {
        if (!this.currentSession) return;

        const poller = setInterval(async () => {
            try {
                const snapshots = await this.getSnapshots(this.currentSession);
                this.snapshotCount = snapshots.length;
                
                if (callback) {
                    callback(snapshots);
                }
            } catch (error) {
                console.error('Error polling snapshots:', error);
            }
        }, interval);

        return () => clearInterval(poller);
    }

    /**
     * Start elapsed time timer
     */
    _startTimer() {
        if (this.timerInterval) {
            clearInterval(this.timerInterval);
        }

        this.timerInterval = setInterval(() => {
            if (this.recordingStartTime) {
                const elapsed = new Date() - this.recordingStartTime;
                this._dispatch('timerUpdate', { elapsed });
            }
        }, 1000);
    }

    /**
     * Stop elapsed time timer
     */
    _stopTimer() {
        if (this.timerInterval) {
            clearInterval(this.timerInterval);
            this.timerInterval = null;
        }
    }

    /**
     * Dispatch custom event
     */
    _dispatch(eventName, detail) {
        window.dispatchEvent(new CustomEvent(`recorder:${eventName}`, { detail }));
    }

    /**
     * Listen for recorder events
     */
    on(eventName, handler) {
        window.addEventListener(`recorder:${eventName}`, handler);
    }

    /**
     * Remove event listener
     */
    off(eventName, handler) {
        window.removeEventListener(`recorder:${eventName}`, handler);
    }
}

// Global recorder instance
const recorder = new RecorderManager();

// Auto-initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    recorder.loadActiveSession();
});
