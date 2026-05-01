import api from '../api/index.js';
import store from '../store/index.js';
import router from '../router/index.js';

let currentPage = 1;
let pageSize = 20;
let currentStatus = '';
let currentSearch = '';
let pollingInterval = null;

function renderTasksPage(container) {
    container.innerHTML = `
        <div class="page-header">
            <div class="flex-between">
                <div>
                    <h1 class="page-title">任务管理</h1>
                    <p class="page-subtitle">管理您的所有视频生成任务</p>
                </div>
                <div class="page-actions">
                    <button class="btn btn-primary" id="btn-create-task">
                        <span>🎬</span> 创建视频
                    </button>
                </div>
            </div>
        </div>

        <div class="card mb-6">
            <div class="card-body">
                <div class="flex-between flex-gap flex-wrap">
                    <div class="flex-gap flex-center">
                        <span class="text-secondary text-sm">状态：</span>
                        <select class="form-select" id="filter-status" style="width: auto; min-width: 140px;">
                            <option value="">全部</option>
                            <option value="pending">等待中</option>
                            <option value="queued">排队中</option>
                            <option value="processing">处理中</option>
                            <option value="completed">已完成</option>
                            <option value="failed">失败</option>
                            <option value="cancelled">已取消</option>
                        </select>
                    </div>
                    <div class="flex-center flex-gap" style="max-width: 400px;">
                        <input 
                            type="text" 
                            class="form-input" 
                            id="search-input"
                            placeholder="搜索任务..."
                            style="flex: 1;"
                        >
                        <button class="btn btn-secondary" id="btn-search">
                            🔍 搜索
                        </button>
                        <button class="btn btn-secondary" id="btn-refresh">
                            🔄 刷新
                        </button>
                    </div>
                </div>
            </div>
        </div>

        <div class="card" id="tasks-card">
            <div class="card-body" id="tasks-list">
                <div class="empty-state">
                    <div class="loading-spinner"></div>
                    <div class="loading-text mt-4">加载任务列表...</div>
                </div>
            </div>
            <div class="card-footer" id="pagination" style="display: none;">
                <div class="flex-between">
                    <div class="text-muted text-sm" id="pagination-info">
                        显示 0 条，共 0 条
                    </div>
                    <div class="flex-gap">
                        <button class="btn btn-sm btn-secondary" id="btn-prev" disabled>
                            上一页
                        </button>
                        <button class="btn btn-sm btn-secondary" id="btn-next" disabled>
                            下一页
                        </button>
                    </div>
                </div>
            </div>
        </div>
    `;

    const btnCreateTask = container.querySelector('#btn-create-task');
    const filterStatus = container.querySelector('#filter-status');
    const searchInput = container.querySelector('#search-input');
    const btnSearch = container.querySelector('#btn-search');
    const btnRefresh = container.querySelector('#btn-refresh');
    const btnPrev = container.querySelector('#btn-prev');
    const btnNext = container.querySelector('#btn-next');

    if (btnCreateTask) {
        btnCreateTask.addEventListener('click', () => {
            showCreateVideoModal();
        });
    }

    if (filterStatus) {
        filterStatus.addEventListener('change', () => {
            currentStatus = filterStatus.value;
            currentPage = 1;
            loadTasks();
        });
    }

    const searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            currentSearch = searchInput.value.trim();
            currentPage = 1;
            loadTasks();
        }
    });

    btnSearch.addEventListener('click', () => {
        currentSearch = searchInput.value.trim();
        currentPage = 1;
        loadTasks();
    });

    btnRefresh.addEventListener('click', () => {
        loadTasks();
    });

    btnPrev.addEventListener('click', () => {
        if (currentPage > 1) {
            currentPage--;
            loadTasks();
        }
    });

    btnNext.addEventListener('click', () => {
        currentPage++;
        loadTasks();
    });

    loadTasks();

    pollingInterval = setInterval(() => {
        loadTasks(true);
    }, 5000);
}

async function loadTasks(silent = false) {
    const tasksList = document.getElementById('tasks-list');
    const pagination = document.getElementById('pagination');

    if (!silent && tasksList) {
        tasksList.innerHTML = `
            <div class="empty-state">
                <div class="loading-spinner"></div>
                <div class="loading-text mt-4">加载任务列表...</div>
            </div>
        `;
    }

    try {
        const params = {
            page: currentPage,
            page_size: pageSize
        };
        if (currentStatus) {
            params.status = currentStatus;
        }
        if (currentSearch) {
            params.search = currentSearch;
        }

        const result = await api.tasks.getList(params);

        if (result.success) {
            const tasks = result.data.items || result.data.tasks || [];
            const total = result.data.total || 0;
            const totalPages = result.data.total_pages || 1;

            if (tasks.length === 0) {
                tasksList.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📋</div>
                        <div class="empty-state-title">暂无任务</div>
                        <div class="empty-state-text">
                            ${currentSearch || currentStatus ? '没有找到匹配的任务' : '创建您的第一个视频任务开始使用'}
                        </div>
                        ${!currentSearch && !currentStatus ? `
                            <button class="btn btn-primary mt-4" id="btn-create-task-empty">
                                创建视频
                            </button>
                        ` : ''}
                    </div>
                `;

                const btnCreateEmpty = tasksList.querySelector('#btn-create-task-empty');
                if (btnCreateEmpty) {
                    btnCreateEmpty.addEventListener('click', () => {
                        showCreateVideoModal();
                    });
                }

                pagination.style.display = 'none';
            } else {
                tasksList.innerHTML = tasks.map(task => `
                    <div class="task-item p-4 mb-3 border border-light rounded-lg hover:bg-tertiary transition cursor-pointer" data-id="${task.id}">
                        <div class="flex-between">
                            <div class="flex-center flex-gap" style="flex: 1; min-width: 0;">
                                <div class="status-icon text-2xl">
                                    ${getStatusIcon(task.status)}
                                </div>
                                <div style="flex: 1; min-width: 0;">
                                    <div class="font-semibold truncate">
                                        ${task.title || '未命名任务'}
                                    </div>
                                    <div class="text-sm text-muted mt-1 flex-center flex-gap">
                                        <span>${task.resolution || '1920x1080'}</span>
                                        <span>·</span>
                                        <span>${task.video_fps || 30} FPS</span>
                                        ${task.video_duration ? `<span>·</span><span>${task.video_duration}s</span>` : ''}
                                    </div>
                                    ${task.status === 'processing' ? `
                                        <div class="mt-2">
                                            <div class="progress-bar" style="height: 6px;">
                                                <div class="progress-bar-fill" style="width: ${task.progress || 0}%;"></div>
                                            </div>
                                            <div class="text-xs text-muted mt-1">
                                                ${task.progress_message || `${Math.round(task.progress || 0)}% 完成
                                            </div>
                                        </div>
                                    ` : ''}
                                </div>
                            </div>
                            <div class="text-right ml-4">
                                <div class="badge ${getBadgeClass(task.status)} mb-2">
                                    ${getStatusText(task.status)}
                                </div>
                                <div class="text-xs text-muted">
                                    ${formatDate(task.created_at)}
                                </div>
                            </div>
                        </div>
                        <div class="task-actions flex-gap mt-3 pt-3 border-t border-light" style="display: none;">
                            ${task.status === 'processing' || task.status === 'pending' || task.status === 'queued' ? `
                                <button class="btn btn-sm btn-danger btn-cancel-task" data-id="${task.id}">
                                    🚫 取消
                                </button>
                            ` : ''}
                            ${task.status === 'completed' ? `
                                <a href="${api.videos.getDownloadUrl(task.id)}" class="btn btn-sm btn-primary" target="_blank">
                                    ⬇️ 下载
                                </a>
                            ` : ''}
                            ${task.status === 'failed' || task.status === 'timed_out' ? `
                                <button class="btn btn-sm btn-secondary btn-retry-task" data-id="${task.id}">
                                    🔄 重试
                                </button>
                            ` : ''}
                            <button class="btn btn-sm btn-secondary btn-view-task" data-id="${task.id}">
                                👁️ 查看
                            </button>
                            <button class="btn btn-sm btn-danger btn-delete-task" data-id="${task.id}">
                                🗑️ 删除
                            </button>
                        </div>
                    </div>
                `).join('');

                tasksList.querySelectorAll('.task-item').forEach(item => {
                    const taskId = item.dataset.id;
                    const actions = item.querySelector('.task-actions');

                    item.addEventListener('click', (e) => {
                        if (e.target.closest('button') || e.target.closest('a')) {
                            return;
                        }
                        if (actions.style.display === 'none') {
                            actions.style.display = 'flex';
                        } else {
                            actions.style.display = 'none';
                        }
                    });

                    const btnCancel = item.querySelector('.btn-cancel-task');
                    const btnRetry = item.querySelector('.btn-retry-task');
                    const btnView = item.querySelector('.btn-view-task');
                    const btnDelete = item.querySelector('.btn-delete-task');

                    if (btnCancel) {
                        btnCancel.addEventListener('click', async (e) => {
                            e.stopPropagation();
                            await cancelTask(taskId);
                        });
                    }

                    if (btnRetry) {
                        btnRetry.addEventListener('click', async (e) => {
                            e.stopPropagation();
                            await retryTask(taskId);
                        });
                    }

                    if (btnView) {
                        btnView.addEventListener('click', (e) => {
                            e.stopPropagation();
                            showTaskDetail(taskId);
                        });
                    }

                    if (btnDelete) {
                        btnDelete.addEventListener('click', async (e) => {
                            e.stopPropagation();
                            await deleteTask(taskId);
                        });
                    }
                });

                pagination.style.display = 'block';

                const paginationInfo = document.getElementById('pagination-info');
                const btnPrev = document.getElementById('btn-prev');
                const btnNext = document.getElementById('btn-next');

                const start = (currentPage - 1) * pageSize + 1;
                const end = Math.min(currentPage * pageSize, total);
                paginationInfo.textContent = `显示 ${start}-${end} 条，共 ${total} 条`;

                btnPrev.disabled = currentPage <= 1;
                btnNext.disabled = currentPage >= totalPages;
            }
        }
    } catch (error) {
        console.error('Failed to load tasks:', error);
        tasksList.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">❌</div>
                <div class="empty-state-title">加载失败</div>
                <div class="empty-state-text">${error.message || '无法加载任务列表'}</div>
                <button class="btn btn-primary mt-4" id="btn-retry-load">
                    重新加载
                </button>
            </div>
        `;

        const btnRetryLoad = tasksList.querySelector('#btn-retry-load');
        if (btnRetryLoad) {
            btnRetryLoad.addEventListener('click', () => loadTasks());
        }
    }
}

async function cancelTask(taskId) {
    try {
        const result = await api.tasks.cancel(taskId);
        if (result.success) {
            store.showSuccess('任务已取消');
            loadTasks();
        }
    } catch (error) {
        store.showError(error.message || '取消任务失败');
    }
}

async function retryTask(taskId) {
    try {
        const result = await api.tasks.retry(taskId);
        if (result.success) {
            store.showSuccess('重试任务已创建');
            loadTasks();
        }
    } catch (error) {
        store.showError(error.message || '重试任务失败');
    }
}

async function deleteTask(taskId) {
    if (!confirm('确定要删除这个任务吗？此操作不可撤销。')) {
        return;
    }

    try {
        const result = await api.tasks.delete(taskId);
        if (result.success) {
            store.showSuccess('任务已删除');
            loadTasks();
        }
    } catch (error) {
        store.showError(error.message || '删除任务失败');
    }
}

function showTaskDetail(taskId) {
    const modalOverlay = document.getElementById('modal-overlay');
    const modalContent = document.getElementById('modal-content');

    if (!modalOverlay || !modalContent) return;

    modalContent.innerHTML = `
        <div class="modal-header">
            <h3 class="modal-title">任务详情</h3>
            <button class="modal-close" id="modal-close">&times;</button>
        </div>
        <div class="modal-body" id="task-detail-content">
            <div class="text-center p-8">
                <div class="loading-spinner"></div>
                <div class="loading-text mt-4">加载中...</div>
            </div>
        </div>
        <div class="modal-footer">
            <button class="btn btn-secondary" id="modal-close-btn">关闭</button>
        </div>
    `;

    modalOverlay.classList.remove('hidden');

    const btnClose = document.getElementById('modal-close');
    const btnCloseModal = document.getElementById('modal-close-btn');

    const closeModal = () => {
        modalOverlay.classList.add('hidden');
    };

    btnClose.addEventListener('click', closeModal);
    btnCloseModal.addEventListener('click', closeModal);
    modalOverlay.addEventListener('click', (e) => {
        if (e.target === modalOverlay) closeModal();
    });

    loadTaskDetail(taskId);
}

async function loadTaskDetail(taskId) {
    const content = document.getElementById('task-detail-content');

    try {
        const result = await api.tasks.getById(taskId);
        if (result.success) {
            const task = result.data;

            content.innerHTML = `
                <div class="mb-6">
                    <div class="flex-between mb-4">
                        <div>
                            <h4 class="font-semibold text-lg">${task.title || '未命名任务'}</h4>
                            <p class="text-muted text-sm mt-1">ID: ${task.id}</p>
                        </div>
                        <div class="badge ${getBadgeClass(task.status)} text-base">
                            ${getStatusIcon(task.status)} ${getStatusText(task.status)}
                        </div>
                    </div>
                </div>

                <div class="grid-2 gap-4 mb-6">
                    <div class="p-3 bg-tertiary rounded-lg">
                        <div class="text-muted text-sm">分辨率</div>
                        <div class="font-semibold">${task.resolution || '1920x1080'}</div>
                    </div>
                    <div class="p-3 bg-tertiary rounded-lg">
                        <div class="text-muted text-sm">帧率</div>
                        <div class="font-semibold">${task.video_fps || 30} FPS</div>
                    </div>
                    <div class="p-3 bg-tertiary rounded-lg">
                        <div class="text-muted text-sm">时长</div>
                        <div class="font-semibold">${task.video_duration ? task.video_duration + ' 秒' : '--'}</div>
                    </div>
                    <div class="p-3 bg-tertiary rounded-lg">
                        <div class="text-muted text-sm">文件大小</div>
                        <div class="font-semibold">${task.file_size_mb ? task.file_size_mb.toFixed(2) + ' MB' : '--'}</div>
                    </div>
                </div>

                <div class="mb-6">
                    <div class="text-muted text-sm mb-2">描述</div>
                    <div class="p-3 bg-tertiary rounded-lg">
                        <pre class="whitespace-pre-wrap text-sm">${task.prompt || '无描述'}</pre>
                    </div>
                </div>

                ${task.status === 'processing' ? `
                    <div class="mb-6">
                        <div class="text-muted text-sm mb-2">处理进度</div>
                        <div class="progress-bar" style="height: 8px;">
                            <div class="progress-bar-fill" style="width: ${task.progress || 0}%;"></div>
                        </div>
                        <div class="text-sm text-muted mt-2">
                            ${task.progress_message || `${Math.round(task.progress || 0)}% 完成`}
                        </div>
                    </div>
                ` : ''}

                ${task.status === 'completed' ? `
                    <div class="mb-6">
                        <div class="text-muted text-sm mb-2">操作</div>
                        <div class="flex-gap">
                            <a href="${api.videos.getDownloadUrl(task.id)}" class="btn btn-primary" target="_blank">
                                ⬇️ 下载视频
                            </a>
                        </div>
                    </div>
                ` : ''}

                ${task.status === 'failed' || task.status === 'timed_out' ? `
                    <div class="mb-6">
                        <div class="text-muted text-sm mb-2">错误信息</div>
                        <div class="p-3 bg-danger rounded-lg text-danger">
                            <pre class="whitespace-pre-wrap text-sm">${task.error_message || '未知错误'}</pre>
                        </div>
                    </div>
                ` : ''}

                <div class="text-muted text-sm">
                    <div class="grid-2 gap-4">
                        <div>创建时间: ${formatDate(task.created_at)}</div>
                        ${task.completed_at ? `<div>完成时间: ${formatDate(task.completed_at)}</div>` : ''}
                    </div>
                </div>
            `;
        }
    } catch (error) {
        content.innerHTML = `
            <div class="text-center p-8">
                <div class="empty-state-icon">❌</div>
                <div class="empty-state-title">加载失败</div>
                <div class="empty-state-text">${error.message || '无法加载任务详情'}</div>
            </div>
        `;
    }
}

function showCreateVideoModal() {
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
                        <option value="text">文本描述</option>
                        <option value="excel">Excel 文件</option>
                        <option value="csv">CSV 文件</option>
                        <option value="markdown">Markdown</option>
                        <option value="json">JSON 数据</option>
                    </select>
                </div>

                <div class="form-group">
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
            fileSelectField.classList.add('hidden');
        } else {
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
                loadTasks();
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

export function cleanupTasks() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
        pollingInterval = null;
    }
}

export default renderTasksPage;
