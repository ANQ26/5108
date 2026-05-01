import api from '../api/index.js';
import store from '../store/index.js';
import router from '../router/index.js';

let statsInterval = null;

function renderDashboardPage(container) {
    const state = store.getState();
    
    container.innerHTML = `
        <div class="page-header">
            <div class="flex-between">
                <div>
                    <h1 class="page-title">控制台</h1>
                    <p class="page-subtitle">
                        欢迎回来，${state.user?.username || state.user?.email || '用户'}
                    </p>
                </div>
                <div class="page-actions">
                    <button class="btn btn-primary" id="btn-create-task">
                        <span>🎬</span> 创建视频
                    </button>
                </div>
            </div>
        </div>

        <div class="stats-grid" id="stats-grid">
            <div class="stat-card">
                <div class="stat-icon primary">🎬</div>
                <div class="stat-info">
                    <div class="stat-value" id="stat-total">--</div>
                    <div class="stat-label">总任务数</div>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon success">✅</div>
                <div class="stat-info">
                    <div class="stat-value" id="stat-completed">--</div>
                    <div class="stat-label">已完成</div>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon warning">⏳</div>
                <div class="stat-info">
                    <div class="stat-value" id="stat-processing">--</div>
                    <div class="stat-label">处理中</div>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon danger">❌</div>
                <div class="stat-info">
                    <div class="stat-value" id="stat-failed">--</div>
                    <div class="stat-label">失败</div>
                </div>
            </div>
        </div>

        <div class="grid-2 mt-8">
            <div class="card">
                <div class="card-header">
                    <h3 class="card-title">最近任务</h3>
                    <button class="btn btn-sm btn-secondary" id="btn-view-all-tasks">
                        查看全部
                    </button>
                </div>
                <div class="card-body" id="recent-tasks">
                    <div class="empty-state">
                        <div class="empty-state-icon">📋</div>
                        <div class="empty-state-title">暂无任务</div>
                        <div class="empty-state-text">创建您的第一个视频任务开始使用</div>
                        <button class="btn btn-primary" id="btn-create-task-empty">
                            创建视频
                        </button>
                    </div>
                </div>
            </div>

            <div class="card">
                <div class="card-header">
                    <h3 class="card-title">配额使用</h3>
                </div>
                <div class="card-body" id="quota-info">
                    <div class="mb-4">
                        <div class="flex-between mb-2">
                            <span class="text-secondary">已使用</span>
                            <span class="font-semibold" id="quota-used">-- / --</span>
                        </div>
                        <div class="progress-bar">
                            <div class="progress-bar-fill" id="quota-progress" style="width: 0%;"></div>
                        </div>
                    </div>
                    <div class="grid-2">
                        <div class="text-center p-3 bg-tertiary rounded-lg">
                            <div class="text-2xl font-bold" id="quota-remaining">--</div>
                            <div class="text-sm text-muted">剩余配额</div>
                        </div>
                        <div class="text-center p-3 bg-tertiary rounded-lg">
                            <div class="text-2xl font-bold" id="quota-duration">--</div>
                            <div class="text-sm text-muted">总时长(分钟)</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div class="card mt-8">
            <div class="card-header">
                <h3 class="card-title">快速开始</h3>
            </div>
            <div class="card-body">
                <div class="grid-4">
                    <div class="text-center p-4 cursor-pointer hover:bg-tertiary rounded-lg transition" id="quick-text">
                        <div class="text-4xl mb-3">📝</div>
                        <div class="font-semibold">文本转视频</div>
                        <div class="text-sm text-muted mt-1">输入描述生成视频</div>
                    </div>
                    <div class="text-center p-4 cursor-pointer hover:bg-tertiary rounded-lg transition" id="quick-excel">
                        <div class="text-4xl mb-3">📊</div>
                        <div class="font-semibold">Excel/CSV</div>
                        <div class="text-sm text-muted mt-1">数据可视化</div>
                    </div>
                    <div class="text-center p-4 cursor-pointer hover:bg-tertiary rounded-lg transition" id="quick-markdown">
                        <div class="text-4xl mb-3">📄</div>
                        <div class="font-semibold">Markdown</div>
                        <div class="text-sm text-muted mt-1">文档转视频</div>
                    </div>
                    <div class="text-center p-4 cursor-pointer hover:bg-tertiary rounded-lg transition" id="quick-files">
                        <div class="text-4xl mb-3">📁</div>
                        <div class="font-semibold">上传文件</div>
                        <div class="text-sm text-muted mt-1">管理数据文件</div>
                    </div>
                </div>
            </div>
        </div>
    `;

    const btnCreateTask = container.querySelector('#btn-create-task');
    const btnCreateTaskEmpty = container.querySelector('#btn-create-task-empty');
    const btnViewAllTasks = container.querySelector('#btn-view-all-tasks');
    const quickText = container.querySelector('#quick-text');
    const quickExcel = container.querySelector('#quick-excel');
    const quickMarkdown = container.querySelector('#quick-markdown');
    const quickFiles = container.querySelector('#quick-files');

    const openCreateModal = (sourceType = 'text') => {
        showCreateVideoModal(sourceType);
    };

    if (btnCreateTask) {
        btnCreateTask.addEventListener('click', () => openCreateModal());
    }

    if (btnCreateTaskEmpty) {
        btnCreateTaskEmpty.addEventListener('click', () => openCreateModal());
    }

    if (btnViewAllTasks) {
        btnViewAllTasks.addEventListener('click', () => {
            router.navigate('tasks');
        });
    }

    if (quickText) {
        quickText.addEventListener('click', () => openCreateModal('text'));
    }

    if (quickExcel) {
        quickExcel.addEventListener('click', () => openCreateModal('excel'));
    }

    if (quickMarkdown) {
        quickMarkdown.addEventListener('click', () => openCreateModal('markdown'));
    }

    if (quickFiles) {
        quickFiles.addEventListener('click', () => {
            router.navigate('files');
        });
    }

    loadStats();
    loadRecentTasks();
    loadQuotaInfo();

    statsInterval = setInterval(() => {
        loadStats();
    }, 10000);
}

async function loadStats() {
    try {
        const result = await api.tasks.getStats();
        if (result.success) {
            const stats = result.data;
            const statTotal = document.getElementById('stat-total');
            const statCompleted = document.getElementById('stat-completed');
            const statProcessing = document.getElementById('stat-processing');
            const statFailed = document.getElementById('stat-failed');

            if (statTotal) statTotal.textContent = stats.total_tasks || 0;
            if (statCompleted) statCompleted.textContent = stats.completed || 0;
            if (statProcessing) statProcessing.textContent = stats.processing || stats.pending || 0;
            if (statFailed) statFailed.textContent = stats.failed || 0;
        }
    } catch (error) {
        console.error('Failed to load stats:', error);
    }
}

async function loadRecentTasks() {
    try {
        const result = await api.tasks.getList({ page: 1, page_size: 5 });
        if (result.success && result.data.items.length > 0) {
            const recentTasks = document.getElementById('recent-tasks');
            const tasks = result.data.items;

            recentTasks.innerHTML = tasks.map(task => `
                <div class="flex-between p-3 mb-2 bg-tertiary rounded-lg cursor-pointer task-item" data-id="${task.id}">
                    <div class="flex-center gap-3">
                        <div class="status-icon">${getStatusIcon(task.status)}</div>
                        <div>
                            <div class="font-semibold truncate" style="max-width: 250px;">
                                ${task.title || '未命名任务'}
                            </div>
                            <div class="text-sm text-muted">
                                ${task.resolution || '1920x1080'} · 
                                ${task.progress ? Math.round(task.progress) : 0}%
                            </div>
                        </div>
                    </div>
                    <div class="text-right">
                        <div class="badge ${getBadgeClass(task.status)}">
                            ${getStatusText(task.status)}
                        </div>
                        <div class="text-sm text-muted mt-1">
                            ${formatDate(task.created_at)}
                        </div>
                    </div>
                </div>
            `).join('');

            recentTasks.querySelectorAll('.task-item').forEach(item => {
                item.addEventListener('click', () => {
                    const taskId = item.dataset.id;
                    router.navigate('tasks');
                });
            });
        }
    } catch (error) {
        console.error('Failed to load recent tasks:', error);
    }
}

async function loadQuotaInfo() {
    try {
        const state = store.getState();
        const user = state.user;

        if (user) {
            const quotaUsed = document.getElementById('quota-used');
            const quotaProgress = document.getElementById('quota-progress');
            const quotaRemaining = document.getElementById('quota-remaining');
            const quotaDuration = document.getElementById('quota-duration');

            const used = user.quota_used || 0;
            const limit = user.quota_limit || 10;
            const remaining = Math.max(0, limit - used);
            const percentage = Math.min(100, (used / limit) * 100);

            if (quotaUsed) quotaUsed.textContent = `${used} / ${limit}`;
            if (quotaProgress) quotaProgress.style.width = `${percentage}%`;
            if (quotaRemaining) quotaRemaining.textContent = remaining;
            if (quotaDuration) quotaDuration.textContent = user.total_duration_minutes || 0;
        }
    } catch (error) {
        console.error('Failed to load quota info:', error);
    }
}

function showCreateVideoModal(sourceType = 'text') {
    const modalOverlay = document.getElementById('modal-overlay');
    const modalContent = document.getElementById('modal-content');

    if (!modalOverlay || !modalContent) return;

    modalContent.innerHTML = `
        <div class="modal-header">
            <h3 class="modal-title">创建视频任务</h3>
            <button class="modal-close" id="modal-close">&times;</button>
        </div>
        <div class="modal-body">
            <form id="create-task-form">
                <div class="form-group">
                    <label class="form-label">任务标题</label>
                    <input 
                        type="text" 
                        class="form-input" 
                        id="task-title" 
                        placeholder="输入任务标题（可选）"
                    >
                </div>

                <div class="form-group">
                    <label class="form-label">源类型</label>
                    <select class="form-select" id="source-type">
                        <option value="text" ${sourceType === 'text' ? 'selected' : ''}>文本描述</option>
                        <option value="excel" ${sourceType === 'excel' ? 'selected' : ''}>Excel 文件</option>
                        <option value="csv" ${sourceType === 'csv' ? 'selected' : ''}>CSV 文件</option>
                        <option value="markdown" ${sourceType === 'markdown' ? 'selected' : ''}>Markdown</option>
                        <option value="json" ${sourceType === 'json' ? 'selected' : ''}>JSON 数据</option>
                    </select>
                </div>

                <div class="form-group" id="prompt-field">
                    <label class="form-label">视频描述 <span class="text-danger">*</span></label>
                    <textarea 
                        class="form-textarea" 
                        id="task-prompt" 
                        placeholder="描述您想要的视频内容，例如：生成一个公司季度销售报告视频，包含柱状图和趋势分析..."
                        rows="4"
                    ></textarea>
                </div>

                <div class="form-group hidden" id="file-select-field">
                    <label class="form-label">选择文件 <span class="text-danger">*</span></label>
                    <select class="form-select" id="selected-file">
                        <option value="">加载文件列表中...</option>
                    </select>
                    <p class="text-sm text-muted mt-1">
                        没有文件？<a href="#" class="text-primary" id="link-upload-file">上传文件</a>
                    </p>
                </div>

                <div class="grid-2">
                    <div class="form-group">
                        <label class="form-label">分辨率</label>
                        <select class="form-select" id="video-resolution">
                            <option value="1920x1080">1920x1080 (Full HD)</option>
                            <option value="1280x720">1280x720 (HD)</option>
                            <option value="3840x2160">3840x2160 (4K)</option>
                            <option value="1080x1920">1080x1920 (竖屏)</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label class="form-label">帧率</label>
                        <select class="form-select" id="video-fps">
                            <option value="30">30 FPS</option>
                            <option value="24">24 FPS (电影)</option>
                            <option value="60">60 FPS (流畅)</option>
                        </select>
                    </div>
                </div>

                <div class="form-group">
                    <label class="form-label">预估时长（秒）</label>
                    <input 
                        type="number" 
                        class="form-input" 
                        id="video-duration" 
                        value="30"
                        min="5"
                        max="300"
                    >
                    <p class="text-sm text-muted mt-1">
                        视频时长范围：5-300 秒
                    </p>
                </div>
            </form>
        </div>
        <div class="modal-footer">
            <button class="btn btn-secondary" id="modal-cancel">取消</button>
            <button class="btn btn-primary" id="btn-submit-task">
                <span id="submit-text">创建任务</span>
                <span id="submit-loading" class="hidden">
                    <span class="loading-spinner" style="width: 16px; height: 16px; border-width: 2px;"></span>
                </span>
            </button>
        </div>
    `;

    modalOverlay.classList.remove('hidden');

    const sourceTypeSelect = document.getElementById('source-type');
    const promptField = document.getElementById('prompt-field');
    const fileSelectField = document.getElementById('file-select-field');
    const selectedFileSelect = document.getElementById('selected-file');
    const btnClose = document.getElementById('modal-close');
    const btnCancel = document.getElementById('modal-cancel');
    const btnSubmit = document.getElementById('btn-submit-task');
    const submitText = document.getElementById('submit-text');
    const submitLoading = document.getElementById('submit-loading');
    const linkUploadFile = document.getElementById('link-upload-file');

    const updateFields = () => {
        const type = sourceTypeSelect.value;
        if (type === 'text' || type === 'markdown') {
            promptField.classList.remove('hidden');
            fileSelectField.classList.add('hidden');
        } else {
            promptField.classList.remove('hidden');
            fileSelectField.classList.remove('hidden');
            loadFileList();
        }
    };

    const loadFileList = async () => {
        try {
            const result = await api.files.getList({ page: 1, page_size: 50 });
            if (result.success) {
                const files = result.data.items;
                if (files.length > 0) {
                    selectedFileSelect.innerHTML = '<option value="">请选择文件</option>' +
                        files.map(f => `<option value="${f.id}">${f.original_filename} (${f.file_size_human})</option>`).join('');
                } else {
                    selectedFileSelect.innerHTML = '<option value="">暂无文件，请先上传</option>';
                }
            }
        } catch (error) {
            console.error('Failed to load files:', error);
            selectedFileSelect.innerHTML = '<option value="">加载失败</option>';
        }
    };

    sourceTypeSelect.addEventListener('change', updateFields);
    updateFields();

    linkUploadFile.addEventListener('click', (e) => {
        e.preventDefault();
        modalOverlay.classList.add('hidden');
        router.navigate('files');
    });

    const closeModal = () => {
        modalOverlay.classList.add('hidden');
    };

    btnClose.addEventListener('click', closeModal);
    btnCancel.addEventListener('click', closeModal);
    modalOverlay.addEventListener('click', (e) => {
        if (e.target === modalOverlay) {
            closeModal();
        }
    });

    btnSubmit.addEventListener('click', async () => {
        const title = document.getElementById('task-title').value.trim() || null;
        const type = sourceTypeSelect.value;
        const prompt = document.getElementById('task-prompt').value.trim();
        const resolution = document.getElementById('video-resolution').value;
        const fps = parseInt(document.getElementById('video-fps').value);
        const duration = parseInt(document.getElementById('video-duration').value);
        const fileId = selectedFileSelect.value || null;

        if (!prompt) {
            store.showError('请输入视频描述');
            return;
        }

        const [width, height] = resolution.split('x').map(Number);

        btnSubmit.disabled = true;
        submitText.classList.add('hidden');
        submitLoading.classList.remove('hidden');

        try {
            const result = await api.tasks.create({
                title,
                prompt,
                source_type: type,
                video_width: width,
                video_height: height,
                video_fps: fps,
                video_duration: duration,
                file_id: fileId ? fileId : undefined
            });

            if (result.success) {
                store.showSuccess('任务创建成功！');
                closeModal();
                router.navigate('tasks');
            } else {
                throw new Error(result.error?.message || '创建失败');
            }
        } catch (error) {
            console.error('Failed to create task:', error);
            store.showError(error.message || '创建任务失败');
        } finally {
            btnSubmit.disabled = false;
            submitText.classList.remove('hidden');
            submitLoading.classList.add('hidden');
        }
    });
}

function getStatusIcon(status) {
    const icons = {
        'pending': '⏳',
        'queued': '📋',
        'processing': '⚙️',
        'completed': '✅',
        'failed': '❌',
        'cancelled': '🚫',
        'timed_out': '⏰'
    };
    return icons[status] || '❓';
}

function getStatusText(status) {
    const texts = {
        'pending': '等待中',
        'queued': '排队中',
        'processing': '处理中',
        'completed': '已完成',
        'failed': '失败',
        'cancelled': '已取消',
        'timed_out': '超时'
    };
    return texts[status] || status;
}

function getBadgeClass(status) {
    const classes = {
        'pending': 'badge-warning',
        'queued': 'badge-secondary',
        'processing': 'badge-info',
        'completed': 'badge-success',
        'failed': 'badge-danger',
        'cancelled': 'badge-secondary',
        'timed_out': 'badge-danger'
    };
    return classes[status] || 'badge-secondary';
}

function formatDate(dateStr) {
    if (!dateStr) return '--';
    const date = new Date(dateStr);
    const now = new Date();
    const diff = now - date;
    
    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return `${Math.floor(diff / 60000)} 分钟前`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)} 小时前`;
    if (diff < 604800000) return `${Math.floor(diff / 86400000)} 天前`;
    
    return date.toLocaleDateString('zh-CN');
}

export function cleanupDashboard() {
    if (statsInterval) {
        clearInterval(statsInterval);
        statsInterval = null;
    }
}

export default renderDashboardPage;
