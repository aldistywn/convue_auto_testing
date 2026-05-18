/**
 * ConVue Test Engine - Generator Module
 * Handles test generation workflows and monitoring
 */

class GeneratorManager {
    constructor() {
        this.generationInProgress = false;
        this.currentGenerationId = null;
        this.generatedSuites = [];
    }

    /**
     * Generate test cases from session snapshots
     */
    async generateTests(sessionId, options = {}) {
        if (!sessionId) {
            throw new Error('Session ID is required');
        }

        if (this.generationInProgress) {
            throw new Error('Generation already in progress');
        }

        this.generationInProgress = true;
        this._dispatch('generationStarted', { sessionId });

        try {
            // Prepare options
            const defaultOptions = {
                framework: 'playwright',
                model: 'gemma4',
                testType: 'functional',
                crossValidate: true,
                addComments: true
            };

            const mergedOptions = { ...defaultOptions, ...options };

            // Call API
            const response = await apiClient.generateTests(sessionId, mergedOptions);

            if (!response.success) {
                throw new Error(response.error || 'Generation failed');
            }

            this.currentGenerationId = response.suite_id;
            this._dispatch('generationComplete', {
                suiteId: response.suite_id,
                testCount: response.test_cases ? response.test_cases.length : 0,
                options: mergedOptions
            });

            return response;
        } catch (error) {
            console.error('Error generating tests:', error);
            this._dispatch('generationError', { error: error.message });
            throw error;
        } finally {
            this.generationInProgress = false;
        }
    }

    /**
     * Get generated test suite
     */
    async getSuite(suiteId) {
        try {
            const response = await apiClient.getGeneratedTests(suiteId);
            return response.success ? response : null;
        } catch (error) {
            console.error('Error getting test suite:', error);
            return null;
        }
    }

    /**
     * Get all generated test suites
     */
    async getAllSuites() {
        try {
            const response = await apiClient.getAllGeneratedTests();
            
            if (response.success) {
                this.generatedSuites = response.suites || [];
                this._dispatch('suitesLoaded', { suites: this.generatedSuites });
                return this.generatedSuites;
            }
            
            return [];
        } catch (error) {
            console.error('Error getting all suites:', error);
            return [];
        }
    }

    /**
     * Format generation options for display
     */
    formatOptions(options) {
        return {
            ...options,
            frameworkDisplay: options.framework ? options.framework.toUpperCase() : 'Unknown',
            modelDisplay: options.model ? options.model.toUpperCase() : 'Unknown',
            testTypeDisplay: options.testType ? options.testType.charAt(0).toUpperCase() + options.testType.slice(1) : 'Unknown'
        };
    }

    /**
     * Monitor generation progress
     */
    monitorProgress(duration = 60000, pollInterval = 1000) {
        return new Promise((resolve, reject) => {
            const startTime = Date.now();
            let progress = 0;

            const updateProgress = () => {
                progress = Math.min(
                    ((Date.now() - startTime) / duration) * 100,
                    90 // Cap at 90% until complete
                );
                this._dispatch('progressUpdate', { progress });
            };

            const pollTimer = setInterval(updateProgress, pollInterval);

            // Simulate completion
            const timeout = setTimeout(() => {
                clearInterval(pollTimer);
                progress = 100;
                this._dispatch('progressUpdate', { progress });
                resolve({ progress: 100, completed: true });
            }, duration);

            // Store for potential cancellation
            this._progressTimer = { timer: pollTimer, timeout };
        });
    }

    /**
     * Render test suite item
     */
    renderSuiteItem(suite) {
        const created = Formatter.formatDate(suite.created);
        const testCount = suite.test_count || 0;

        return `
            <div class="test-suite-item" onclick="generator.selectSuite('${suite.suite_id}')">
                <div>
                    <div class="fw-bold">${Formatter.escapeHtml(suite.name)}</div>
                    <div class="text-muted small">
                        <i class="fas fa-calendar"></i> ${created}
                    </div>
                    <div class="text-muted small">
                        <i class="fas fa-flask"></i> ${testCount} test(s)
                    </div>
                </div>
                <div>
                    <span class="badge bg-success">${suite.status || 'Ready'}</span>
                </div>
            </div>
        `;
    }

    /**
     * Render test case item
     */
    renderTestItem(test, index) {
        const status = test.status || 'pending';
        const statusClass = status === 'passed' ? 'success' : (status === 'failed' ? 'danger' : 'warning');

        return `
            <div class="test-case-item" onclick="generator.selectTest(this, ${index})">
                <div>
                    <div class="fw-bold">${Formatter.escapeHtml(test.name || 'Test ' + (index + 1))}</div>
                    <div class="text-muted small">${Formatter.escapeHtml(test.description || 'No description')}</div>
                </div>
                <div>
                    <span class="badge bg-${statusClass}">
                        <i class="fas fa-circle"></i> ${status}
                    </span>
                </div>
            </div>
        `;
    }

    /**
     * Render test code with syntax highlighting
     */
    renderTestCode(code) {
        const escaped = Formatter.escapeHtml(code);
        const highlighted = this._highlightCode(escaped);
        return `<code class="language-javascript">${highlighted}</code>`;
    }

    /**
     * Simple syntax highlighting
     */
    _highlightCode(code) {
        return code
            .replace(/\b(async|await|function|const|let|var|if|else|for|while|return|new|class|extends|import|export|from)\b/g, '<span style="color:#667eea">$1</span>')
            .replace(/(['"])(.*?)\1/g, '<span style="color:#28a745">$1$2$1</span>')
            .replace(/\/\/.*$/gm, '<span style="color:#666">//$&</span>');
    }

    /**
     * Export test suite
     */
    async exportSuite(suiteId, format = 'zip') {
        try {
            const response = await fetch('/api/generated-tests/export', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ suite_id: suiteId, format })
            });

            if (response.ok) {
                const blob = await response.blob();
                this._downloadBlob(blob, `test-suite-${suiteId}.${format}`);
                this._dispatch('exportComplete', { suiteId, format });
                return true;
            } else {
                throw new Error(`HTTP ${response.status}`);
            }
        } catch (error) {
            console.error('Error exporting suite:', error);
            this._dispatch('exportError', { error: error.message });
            throw error;
        }
    }

    /**
     * Download blob as file
     */
    _downloadBlob(blob, filename) {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
    }

    /**
     * Select a test suite
     */
    selectSuite(suiteId) {
        this._dispatch('suiteSelected', { suiteId });
    }

    /**
     * Select a test
     */
    selectTest(element, index) {
        document.querySelectorAll('.test-case-item').forEach(item => {
            item.classList.remove('selected');
        });
        if (element) {
            element.classList.add('selected');
        }
        this._dispatch('testSelected', { index });
    }

    /**
     * Get current generation status
     */
    getStatus() {
        return {
            inProgress: this.generationInProgress,
            currentSuiteId: this.currentGenerationId,
            suiteCount: this.generatedSuites.length
        };
    }

    /**
     * Dispatch custom event
     */
    _dispatch(eventName, detail) {
        window.dispatchEvent(new CustomEvent(`generator:${eventName}`, { detail }));
    }

    /**
     * Listen for generator events
     */
    on(eventName, handler) {
        window.addEventListener(`generator:${eventName}`, handler);
    }

    /**
     * Remove event listener
     */
    off(eventName, handler) {
        window.removeEventListener(`generator:${eventName}`, handler);
    }
}

// Global generator instance
const generator = new GeneratorManager();

// Auto-initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    generator.getAllSuites();
});


/**
 * Template Manager - Handles template selection and loading
 */
class TemplateSystemManager {
    constructor() {
        this.templates = [];
        this.selectedTemplate = null;
    }

    async loadTemplates() {
        try {
            console.log("Loading templates from /api/templates...");
            const response = await apiClient.request('/api/templates', {
                method: 'GET'
            });
            
            console.log("API Response:", response);
            
            if (response && response.success) {
                this.templates = response.templates || [];
                console.log(`✅ Loaded ${this.templates.length} templates`);
                this.renderTemplateOptions();
                return this.templates;
            } else {
                console.error("API returned failure:", response);
                throw new Error(response?.error || 'Failed to load templates');
            }
        } catch (error) {
            console.error('Failed to load templates:', error);
            console.error('Error details:', error.message, error.stack);
            // Fallback to empty templates
            this.templates = [];
            return [];
        }
    }
        return [];
    }

    renderTemplateOptions() {
        const select = document.getElementById('templateSelect');
        if (!select) return;

        select.innerHTML = '<option value="">-- Select a template --</option>';
        
        this.templates.forEach(template => {
            const option = document.createElement('option');
            option.value = template.template_id;
            option.textContent = `${template.name} (${template.framework})`;
            option.dataset.framework = template.framework;
            option.dataset.format = template.format_type;
            select.appendChild(option);
        });
    }

    getSelectedTemplate() {
        const select = document.getElementById('templateSelect');
        if (!select || !select.value) return null;
        
        return this.templates.find(t => t.template_id === select.value);
    }

    updateTemplateInfo() {
        const template = this.getSelectedTemplate();
        const descEl = document.getElementById('templateDesc');
        
        if (template && descEl) {
            descEl.textContent = template.description;
        }
    }
}

// Global instances
window.generatorManager = window.generatorManager || new GeneratorManager();
window.templateSystemManager = window.templateSystemManager || new TemplateSystemManager();

// Initialize templates on page load
async function initializeTemplates() {
    console.log("Initializing templates...");
    try {
        await window.templateSystemManager.loadTemplates();
        console.log("✅ Templates loaded successfully");
    } catch (error) {
        console.error("❌ Failed to load templates:", error);
        // Show default templates if loading fails
        window.templateSystemManager.templates = [];
    }
}

// Run on page load
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeTemplates);
} else {
    initializeTemplates();
}

// Also ensure templates load when generator page loads
document.addEventListener('DOMContentLoaded', () => {
    // Give a small delay to ensure DOM is ready
    setTimeout(() => {
        const templateSelect = document.getElementById('templateSelect');
        if (templateSelect && templateSelect.options.length === 1) {
            // Only has the loading option, so templates haven't loaded yet
            initializeTemplates();
        }
    }, 100);
});

// Global function for template update
window.updateTemplateInfo = function() {
    window.templateSystemManager.updateTemplateInfo();
};
