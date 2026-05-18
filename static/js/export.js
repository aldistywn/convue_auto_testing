/**
 * ConVue Test Engine - Export Module
 * Handles exporting tests in various formats
 */

class ExportManager {
    constructor() {
        this.exportQueue = [];
        this.exportHistory = StorageManager.get('exportHistory', []);
    }

    /**
     * Export test suite as ZIP
     */
    async exportAsZIP(suiteId, suiteName = 'test-suite') {
        return this._export(suiteId, 'zip', suiteName);
    }

    /**
     * Export test suite as JSON
     */
    async exportAsJSON(suiteId, suiteName = 'test-suite') {
        return this._export(suiteId, 'json', suiteName);
    }

    /**
     * Export test suite as JavaScript files
     */
    async exportAsJS(suiteId, suiteName = 'test-suite') {
        return this._export(suiteId, 'js', suiteName);
    }

    /**
     * Internal export handler
     */
    async _export(suiteId, format, filename) {
        try {
            const exportItem = {
                suiteId,
                format,
                filename,
                status: 'exporting',
                startedAt: new Date().toISOString(),
                completedAt: null
            };

            this.exportQueue.push(exportItem);
            this._dispatch('exportStarted', exportItem);

            const response = await fetch('/api/generated-tests/export', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ suite_id: suiteId, format })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const blob = await response.blob();
            const downloadName = `${filename}-${suiteId}.${this._getExtension(format)}`;
            
            this._downloadBlob(blob, downloadName);

            exportItem.status = 'completed';
            exportItem.completedAt = new Date().toISOString();
            exportItem.downloadName = downloadName;

            this._addToHistory(exportItem);
            this._dispatch('exportCompleted', exportItem);

            return exportItem;
        } catch (error) {
            const errorItem = {
                suiteId,
                format,
                filename,
                status: 'failed',
                error: error.message,
                startedAt: new Date().toISOString()
            };

            this._dispatch('exportFailed', errorItem);
            throw error;
        }
    }

    /**
     * Get file extension for format
     */
    _getExtension(format) {
        const extensions = {
            'zip': 'zip',
            'json': 'json',
            'js': 'js'
        };
        return extensions[format] || format;
    }

    /**
     * Download blob as file
     */
    _downloadBlob(blob, filename) {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
    }

    /**
     * Add to export history
     */
    _addToHistory(item) {
        this.exportHistory.unshift(item);
        // Keep last 10 exports
        if (this.exportHistory.length > 10) {
            this.exportHistory = this.exportHistory.slice(0, 10);
        }
        StorageManager.set('exportHistory', this.exportHistory);
    }

    /**
     * Get export history
     */
    getHistory() {
        return this.exportHistory;
    }

    /**
     * Clear export history
     */
    clearHistory() {
        this.exportHistory = [];
        StorageManager.remove('exportHistory');
        this._dispatch('historyCleared', {});
    }

    /**
     * Get export queue status
     */
    getQueueStatus() {
        return {
            total: this.exportQueue.length,
            exporting: this.exportQueue.filter(e => e.status === 'exporting').length,
            completed: this.exportQueue.filter(e => e.status === 'completed').length,
            failed: this.exportQueue.filter(e => e.status === 'failed').length
        };
    }

    /**
     * Generate export format selector HTML
     */
    renderFormatSelector(suiteId, suiteName = 'tests') {
        return `
            <div class="export-formats">
                <button class="btn btn-sm btn-outline-primary me-2" 
                        onclick="exporter.exportAsZIP('${suiteId}', '${suiteName}')">
                    <i class="fas fa-file-archive"></i> ZIP
                </button>
                <button class="btn btn-sm btn-outline-primary me-2"
                        onclick="exporter.exportAsJSON('${suiteId}', '${suiteName}')">
                    <i class="fas fa-file-code"></i> JSON
                </button>
                <button class="btn btn-sm btn-outline-primary"
                        onclick="exporter.exportAsJS('${suiteId}', '${suiteName}')">
                    <i class="fas fa-file-code"></i> JavaScript
                </button>
            </div>
        `;
    }

    /**
     * Render export history item
     */
    renderHistoryItem(item) {
        const started = Formatter.formatDate(item.startedAt);
        const statusIcon = {
            'completed': '<i class="fas fa-check-circle text-success"></i>',
            'failed': '<i class="fas fa-times-circle text-danger"></i>',
            'exporting': '<i class="fas fa-spinner fa-spin text-info"></i>'
        }[item.status] || '<i class="fas fa-question-circle"></i>';

        return `
            <div class="export-history-item">
                <div>
                    ${statusIcon}
                    <span class="ms-2">${item.filename}.${this._getExtension(item.format)}</span>
                    <div class="text-muted small">${started}</div>
                </div>
                <div>
                    <button class="btn btn-sm btn-outline-secondary" 
                            onclick="exporter.retryExport('${item.suiteId}', '${item.format}', '${item.filename}')"
                            ${item.status !== 'failed' ? 'disabled' : ''}>
                        <i class="fas fa-redo"></i> Retry
                    </button>
                </div>
            </div>
        `;
    }

    /**
     * Retry failed export
     */
    async retryExport(suiteId, format, filename) {
        try {
            const mapFormat = {
                'zip': this.exportAsZIP,
                'json': this.exportAsJSON,
                'js': this.exportAsJS
            };

            const method = mapFormat[format];
            if (method) {
                await method.call(this, suiteId, filename);
                NotificationManager.success('Export retry successful!');
            }
        } catch (error) {
            NotificationManager.error('Export retry failed: ' + error.message);
        }
    }

    /**
     * Dispatch custom event
     */
    _dispatch(eventName, detail) {
        window.dispatchEvent(new CustomEvent(`export:${eventName}`, { detail }));
    }

    /**
     * Listen for export events
     */
    on(eventName, handler) {
        window.addEventListener(`export:${eventName}`, handler);
    }

    /**
     * Remove event listener
     */
    off(eventName, handler) {
        window.removeEventListener(`export:${eventName}`, handler);
    }
}

// Global export manager instance
const exporter = new ExportManager();

// Listen for export events and show notifications
exporter.on('exportStarted', (event) => {
    NotificationManager.info('📦 Export started: ' + event.detail.filename);
});

exporter.on('exportCompleted', (event) => {
    NotificationManager.success('✅ Export completed: ' + event.detail.downloadName);
});

exporter.on('exportFailed', (event) => {
    NotificationManager.error('❌ Export failed: ' + event.detail.error);
});
