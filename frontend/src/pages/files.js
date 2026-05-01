import api from '../api/index.js';
import store from '../store/index.js';

let currentPage = 1;
let pageSize = 20;
let currentFileType = '';
let currentSearch = '';

function renderFilesPage(container) {
    container.innerHTML = `
        <div class="page-header">
            <div class="flex-between">
                <div>
                    <h1 class="page-title">文件管理</h1>
                    <p class="page-subtitle">管理您的数据文件，支持 Excel、CSV、JSON、Markdown 等格式</p>
                </div>
                <div class="page-actions">
                    <button class="btn btn-primary" id="btn-upload-file">
                        <span>📤</span> 上传文件
                    </button>
                </div>
            </div>
        </div>

        <div class="card mb-6">
            <div class="card-body">
                <div class="flex-between flex-gap flex-wrap">
                    <div class="flex-gap flex-center">
                        <span class="text-secondary text-sm">类型：</span>
                        <select class="form-select" id="filter-type" style="width: auto; min-width: 140px;">
                            <option value="">全部</option>
                            <option value="excel">Excel</option>
                            <option value="csv">CSV</option>
                            <option value="json">JSON</option>
                            <option value="markdown">Markdown</option>
                            <option value="text">文本</option>
                        </select>
                    </div>
                    <div class="flex-center flex-gap" style="max-width: 400px;">
                        <input 
                            type="text" 
                            class="form-input" 
                            id="search-input"
                            placeholder="搜索文件..."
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

        <div class="card">
            <div class="card-body" id="files-list">
                <div class="empty-state">
                    <div class="loading-spinner"></div>
                    <div class="loading-text mt-4">加载文件列表...</div>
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

        <div class="card mt-6">
            <div class="card-header">
                <h3 class="card-title">支持的文件格式</h3>
            </div>
            <div class="card-body">
                <div class="grid-4">
                    <div class="text-center p-4">
                        <div class="text-4xl mb-2">📊</div>
                        <div class="font-semibold">Excel</div>
                        <div class="text-sm text-muted">.xlsx, .xls, .xlsm</div>
                    </div>
                    <div class="text-center p-4">
                        <div class="text-4xl mb-2">📄</div>
                        <div class="font-semibold">CSV</div>
                        <div class="text-sm text-muted">.csv</div>
                    </div>
                    <div class="text-center p-4">
                        <div class="text-4xl mb-2">📋</div>
                        <div class="font-semibold">JSON</div>
                        <div class="text-sm text-muted">.json</div>
                    </div>
                    <div class="text-center p-4">
                        <div class="text-4xl mb-2">📝</div>
                        <div class="font-semibold">Markdown/Text</div>
                        <div class="text-sm text-muted">.md, .markdown, .txt</div>
                    </div>
                </div>
            </div>
        </div>
    `;

    const btnUploadFile = container.querySelector('#btn-upload-file');
    const filterType = container.querySelector('#filter-type');
    const searchInput = container.querySelector('#search-input');
    const btnSearch = container.querySelector('#btn-search');
    const btnRefresh = container.querySelector('#btn-refresh');
    const btnPrev = container.querySelector('#btn-prev');
    const btnNext = container.querySelector('#btn-next');

    if (btnUploadFile) {
        btnUploadFile.addEventListener('click', () => {
            showUploadModal();
        });
    }

    if (filterType) {
        filterType.addEventListener('change', () => {
            currentFileType = filterType.value;
            currentPage = 1;
            loadFiles();
        });
    }

    searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            currentSearch = searchInput.value.trim();
            currentPage = 1;
            loadFiles();
        }
    });

    btnSearch.addEventListener('click', () => {
        currentSearch = searchInput.value.trim();
        currentPage = 1;
        loadFiles();
    });

    btnRefresh.addEventListener('click', () => {
        loadFiles();
    });

    btnPrev.addEventListener('click', () => {
        if (currentPage > 1) {
            currentPage--;
            loadFiles();
        }
    });

    btnNext.addEventListener('click', () => {
        currentPage++;
        loadFiles();
    });

    loadFiles();
}

async function loadFiles() {
    const filesList = document.getElementById('files-list');
    const pagination = document.getElementById('pagination');

    filesList.innerHTML = `
        <div class="empty-state">
            <div class="loading-spinner"></div>
            <div class="loading-text mt-4">加载文件列表...</div>
        </div>
    `;

    try {
        const params = {
            page: currentPage,
            page_size: pageSize
        };
        if (currentFileType) {
            params.file_type = currentFileType;
        }
        if (currentSearch) {
            params.search = currentSearch;
        }

        const result = await api.files.getList(params);

        if (result.success) {
            const files = result.data.items || result.data.files || [];
            const total = result.data.total || 0;
            const totalPages = result.data.total_pages || 1;

            if (files.length === 0) {
                filesList.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📁</div>
                        <div class="empty-state-title">暂无文件</div>
                        <div class="empty-state-text">
                            ${currentSearch || currentFileType ? '没有找到匹配的文件' : '上传您的第一个数据文件开始使用'}
                        </div>
                        ${!currentSearch && !currentFileType ? `
                            <button class="btn btn-primary mt-4" id="btn-upload-empty">
                                上传文件
                            </button>
                        ` : ''}
                    </div>
                `;

                const btnUploadEmpty = filesList.querySelector('#btn-upload-empty');
                if (btnUploadEmpty) {
                    btnUploadEmpty.addEventListener('click', () => {
                        showUploadModal();
                    });
                }

                pagination.style.display = 'none';
            } else {
                filesList.innerHTML = files.map(file => `
                    <div class="file-item p-4 mb-3 border border-light rounded-lg hover:bg-tertiary transition">
                        <div class="flex-between">
                            <div class="flex-center flex-gap" style="flex: 1; min-width: 0;">
                                <div class="file-icon text-3xl">
                                    ${getFileIcon(file.file_type)}
                                </div>
                                <div style="flex: 1; min-width: 0;">
                                    <div class="font-semibold truncate">
                                        ${file.original_filename}
                                    </div>
                                    <div class="text-sm text-muted mt-1 flex-center flex-gap">
                                        <span>${getFileTypeText(file.file_type)}</span>
                                        <span>·</span>
                                        <span>${file.file_size_human || formatFileSize(file.file_size_bytes)}</span>
                                    </div>
                                    <div class="flex-center flex-gap mt-1">
                                        <span class="badge ${getScanBadgeClass(file.scan_status)}">
                                            ${getScanStatusText(file.scan_status)}
                                        </span>
                                        ${file.is_safe === false ? `
                                            <span class="badge badge-danger">⚠️ 可疑文件</span>
                                        ` : ''}
                                    </div>
                                </div>
                            </div>
                            <div class="text-right ml-4">
                                <div class="text-xs text-muted">
                                    ${formatDate(file.created_at)}
                                </div>
                                <div class="text-xs text-muted mt-1">
                                    使用次数: ${file.used_in_tasks_count || 0}
                                </div>
                            </div>
                        </div>
                        <div class="file-actions flex-gap mt-3 pt-3 border-t border-light" style="display: none;">
                            ${file.is_scan_complete === false ? `
                                <button class="btn btn-sm btn-secondary btn-scan-file" data-id="${file.id}">
                                    🔍 扫描
                                </button>
                            ` : ''}
                            <button class="btn btn-sm btn-danger btn-delete-file" data-id="${file.id}">
                                🗑️ 删除
                            </button>
                        </div>
                    </div>
                `).join('');

                filesList.querySelectorAll('.file-item').forEach(item => {
                    const fileId = item.dataset.id;
                    const actions = item.querySelector('.file-actions');

                    item.addEventListener('click', (e) => {
                        if (e.target.closest('button')) {
                            return;
                        }
                        if (actions.style.display === 'none') {
                            actions.style.display = 'flex';
                        } else {
                            actions.style.display = 'none';
                        }
                    });

                    const btnScan = item.querySelector('.btn-scan-file');
                    const btnDelete = item.querySelector('.btn-delete-file');

                    if (btnScan) {
                        btnScan.addEventListener('click', async (e) => {
                            e.stopPropagation();
                            await scanFile(fileId);
                        });
                    }

                    if (btnDelete) {
                        btnDelete.addEventListener('click', async (e) => {
                            e.stopPropagation();
                            await deleteFile(fileId);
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
        console.error('Failed to load files:', error);
        filesList.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">❌</div>
                <div class="empty-state-title">加载失败</div>
                <div class="empty-state-text">${error.message || '无法加载文件列表'}</div>
                <button class="btn btn-primary mt-4" id="btn-retry-load">
                    重新加载
                </button>
            </div>
        `;

        const btnRetryLoad = filesList.querySelector('#btn-retry-load');
        if (btnRetryLoad) {
            btnRetryLoad.addEventListener('click', () => loadFiles());
        }
    }
}

function showUploadModal() {
    const modalOverlay = document.getElementById('modal-overlay');
    const modalContent = document.getElementById('modal-content');

    if (!modalOverlay || !modalContent) return;

    modalContent.innerHTML = `
        <div class="modal-header">
            <h3 class="modal-title">上传文件</h3>
            <button class="modal-close" id="modal-close">&times;</button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label class="form-label">选择文件</label>
                <div class="file-upload-area" id="upload-area">
                    <input type="file" id="file-input" class="file-upload-input" accept=".xlsx,.xls,.xlsm,.csv,.json,.md,.markdown,.txt">
                    <div class="file-upload-icon">📤</div>
                    <div class="file-upload-text">点击选择文件或拖拽到此处</div>
                    <div class="file-upload-hint">支持的格式：Excel (.xlsx, .xls), CSV, JSON, Markdown, Text</div>
                </div>
                <div id="selected-file-info" style="display: none;" class="mt-3">
                    <div class="p-3 bg-tertiary rounded-lg flex-center flex-gap">
                        <span id="selected-file-icon">📄</span>
                        <div style="flex: 1;">
                            <div class="font-semibold" id="selected-file-name">--</div>
                            <div class="text-sm text-muted" id="selected-file-size">--</div>
                        </div>
                        <button class="btn btn-sm btn-secondary" id="btn-clear-file">×</button>
                    </div>
                </div>
            </div>
            <div class="form-group">
                <label class="form-label">描述（可选）</label>
                <textarea 
                    class="form-textarea" 
                    id="file-description" 
                    placeholder="添加文件描述..."
                    rows="2"
                ></textarea>
            </div>
            <div class="alert alert-info">
                <strong>安全提示：</strong>所有上传的文件将进行安全扫描。支持的最大文件大小：50MB
            </div>
        </div>
        <div class="modal-footer">
            <button class="btn btn-secondary" id="modal-cancel">取消</button>
            <button class="btn btn-primary" id="btn-upload" disabled>
                <span id="upload-text">上传</span>
                <span id="upload-loading" class="hidden">
                    <span class="loading-spinner" style="width: 16px; height: 16px; border-width: 2px;"></span>
                </span>
            </button>
        </div>
    `;

    modalOverlay.classList.remove('hidden');

    const uploadArea = document.getElementById('upload-area');
    const fileInput = document.getElementById('file-input');
    const selectedFileInfo = document.getElementById('selected-file-info');
    const selectedFileName = document.getElementById('selected-file-name');
    const selectedFileSize = document.getElementById('selected-file-size');
    const btnClearFile = document.getElementById('btn-clear-file');
    const btnClose = document.getElementById('modal-close');
    const btnCancel = document.getElementById('modal-cancel');
    const btnUpload = document.getElementById('btn-upload');
    const uploadText = document.getElementById('upload-text');
    const uploadLoading = document.getElementById('upload-loading');
    const fileDescription = document.getElementById('file-description');

    let selectedFile = null;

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

    uploadArea.addEventListener('click', () => {
        fileInput.click();
    });

    fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) {
            handleFileSelect(file);
        }
    });

    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('dragover');
    });

    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file) {
            handleFileSelect(file);
        }
    });

    btnClearFile.addEventListener('click', (e) => {
        e.stopPropagation();
        clearFileSelection();
    });

    function handleFileSelect(file) {
        const allowedExtensions = ['.xlsx', '.xls', '.xlsm', '.csv', '.json', '.md', '.markdown', '.txt'];
        const fileName = file.name.toLowerCase();
        const hasValidExtension = allowedExtensions.some(ext => fileName.endsWith(ext));

        if (!hasValidExtension) {
            store.showError('不支持的文件格式。请上传 Excel、CSV、JSON、Markdown 或文本文件。');
            return;
        }

        const maxSize = 50 * 1024 * 1024;
        if (file.size > maxSize) {
            store.showError('文件大小超过限制。最大支持 50MB。');
            return;
        }

        selectedFile = file;
        selectedFileName.textContent = file.name;
        selectedFileSize.textContent = formatFileSize(file.size);
        selectedFileInfo.style.display = 'block';
        btnUpload.disabled = false;
    }

    function clearFileSelection() {
        selectedFile = null;
        fileInput.value = '';
        selectedFileInfo.style.display = 'none';
        btnUpload.disabled = true;
    }

    btnUpload.addEventListener('click', async () => {
        if (!selectedFile) {
            store.showError('请选择要上传的文件');
            return;
        }

        btnUpload.disabled = true;
        uploadText.classList.add('hidden');
        uploadLoading.classList.remove('hidden');

        try {
            const result = await api.files.upload(selectedFile, fileDescription.value.trim() || null);

            if (result.success) {
                store.showSuccess('文件上传成功！');
                closeModal();
                loadFiles();
            } else {
                throw new Error(result.error?.message || '上传失败');
            }
        } catch (error) {
            console.error('Upload error:', error);
            store.showError(error.message || '上传文件失败');
        } finally {
            btnUpload.disabled = false;
            uploadText.classList.remove('hidden');
            uploadLoading.classList.add('hidden');
        }
    });
}

async function scanFile(fileId) {
    try {
        const result = await api.files.scan(fileId);
        if (result.success) {
            store.showInfo('文件扫描已启动');
            setTimeout(loadFiles, 2000);
        }
    } catch (error) {
        store.showError(error.message || '扫描文件失败');
    }
}

async function deleteFile(fileId) {
    if (!confirm('确定要删除这个文件吗？此操作不可撤销。')) {
        return;
    }

    try {
        const result = await api.files.delete(fileId);
        if (result.success) {
            store.showSuccess('文件已删除');
            loadFiles();
        }
    } catch (error) {
        store.showError(error.message || '删除文件失败');
    }
}

function getFileIcon(type) {
    const icons = {
        'excel': '📊',
        'csv': '📄',
        'json': '📋',
        'markdown': '📝',
        'text': '📝',
        'other': '📁'
    };
    return icons[type] || icons['other'];
}

function getFileTypeText(type) {
    const texts = {
        'excel': 'Excel',
        'csv': 'CSV',
        'json': 'JSON',
        'markdown': 'Markdown',
        'text': '文本',
        'other': '其他'
    };
    return texts[type] || type;
}

function getScanBadgeClass(status) {
    const classes = {
        'pending': 'badge-secondary',
        'scanning': 'badge-info',
        'clean': 'badge-success',
        'suspicious': 'badge-warning',
        'malicious': 'badge-danger',
        'failed': 'badge-danger'
    };
    return classes[status] || 'badge-secondary';
}

function getScanStatusText(status) {
    const texts = {
        'pending': '等待扫描',
        'scanning': '扫描中',
        'clean': '安全',
        'suspicious': '可疑',
        'malicious': '恶意',
        'failed': '扫描失败'
    };
    return texts[status] || status;
}

function formatFileSize(bytes) {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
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

export default renderFilesPage;
