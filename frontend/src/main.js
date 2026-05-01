import './styles/main.css';
import router from './router/index.js';
import store from './store/index.js';
import api from './api/index.js';

import renderHomePage from './pages/home.js';
import renderLoginPage from './pages/login.js';
import renderRegisterPage from './pages/register.js';
import renderDashboardPage, { cleanupDashboard } from './pages/dashboard.js';
import renderTasksPage, { cleanupTasks } from './pages/tasks.js';
import renderFilesPage from './pages/files.js';

router.register('home', () => {
    cleanupPage();
    renderHomePage(container);
});

router.register('login', () => {
    cleanupPage();
    renderLoginPage(container);
});

router.register('register', () => {
    cleanupPage();
    renderRegisterPage(container);
});

router.register('dashboard', () => {
    cleanupPage();
    renderDashboardPage(container);
});

router.register('tasks', () => {
    cleanupPage();
    renderTasksPage(container);
});

router.register('files', () => {
    cleanupPage();
    renderFilesPage(container);
});

const container = document.getElementById('page-container');

function cleanupPage() {
    cleanupDashboard();
    cleanupTasks();
}

function updateNavigation() {
    const state = store.getState();
    const navLinks = document.querySelectorAll('.nav-link');
    const headerActions = document.getElementById('header-actions');
    const nav = document.getElementById('nav');

    navLinks.forEach(link => {
        const page = link.dataset.page;
        if (page === state.currentPage) {
            link.classList.add('active');
        } else {
            link.classList.remove('active');
        }
    });

    if (state.isAuthenticated && state.user) {
        const username = state.user.username || state.user.email?.split('@')[0] || '用户';
        const avatar = username.charAt(0).toUpperCase();

        headerActions.innerHTML = `
            <div class="flex-center flex-gap">
                <div class="text-sm text-secondary">
                    <span class="font-semibold">${state.user.quota_used || 0}</span>
                    <span>/</span>
                    <span>${state.user.quota_limit || 10}</span>
                    <span class="text-muted">配额</span>
                </div>
                <div class="dropdown">
                    <button class="btn btn-secondary btn-icon" id="user-menu-btn">
                        <div class="avatar avatar-sm">${avatar}</div>
                    </button>
                    <div class="dropdown-menu" id="user-menu">
                        <div class="dropdown-item" data-page="dashboard">
                            📊 控制台
                        </div>
                        <div class="dropdown-item" data-page="tasks">
                            📋 任务管理
                        </div>
                        <div class="dropdown-item" data-page="files">
                            📁 文件管理
                        </div>
                        <div class="dropdown-divider"></div>
                        <div class="dropdown-item danger" id="btn-logout">
                            🚪 退出登录
                        </div>
                    </div>
                </div>
            </div>
        `;

        const userMenuBtn = document.getElementById('user-menu-btn');
        const userMenu = document.getElementById('user-menu');
        const btnLogout = document.getElementById('btn-logout');

        userMenuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            userMenu.classList.toggle('show');
        });

        document.addEventListener('click', () => {
            userMenu.classList.remove('show');
        });

        userMenu.querySelectorAll('.dropdown-item[data-page]').forEach(item => {
            item.addEventListener('click', (e) => {
                e.stopPropagation();
                const page = item.dataset.page;
                userMenu.classList.remove('show');
                router.navigate(page);
            });
        });

        if (btnLogout) {
            btnLogout.addEventListener('click', async (e) => {
                e.stopPropagation();
                await handleLogout();
            });
        }

        nav.innerHTML = `
            <a href="#" data-page="dashboard" class="nav-link">控制台</a>
            <a href="#" data-page="tasks" class="nav-link">任务</a>
            <a href="#" data-page="files" class="nav-link">文件</a>
        `;
    } else {
        headerActions.innerHTML = `
            <button class="btn btn-secondary" id="btn-login">登录</button>
            <button class="btn btn-primary" id="btn-register">注册</button>
        `;

        const btnLogin = document.getElementById('btn-login');
        const btnRegister = document.getElementById('btn-register');

        if (btnLogin) {
            btnLogin.addEventListener('click', () => {
                router.navigate('login');
            });
        }

        if (btnRegister) {
            btnRegister.addEventListener('click', () => {
                router.navigate('register');
            });
        }

        nav.innerHTML = `
            <a href="#" data-page="home" class="nav-link active">首页</a>
        `;
    }

    nav.querySelectorAll('.nav-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const page = link.dataset.page;
            router.navigate(page);
        });
    });
}

async function handleLogout() {
    try {
        await api.auth.logout();
    } catch (error) {
        console.error('Logout API error:', error);
    }

    store.clearUser();
    store.showInfo('已退出登录');
    router.navigate('home');
}

function showNotification(notification) {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const icons = {
        'success': '✅',
        'error': '❌',
        'warning': '⚠️',
        'info': 'ℹ️'
    };

    const toast = document.createElement('div');
    toast.className = `toast toast-${notification.type}`;
    toast.id = `toast-${notification.id}`;

    toast.innerHTML = `
        <span class="toast-icon">${icons[notification.type] || 'ℹ️'}</span>
        <div class="toast-content">
            <div class="toast-title">${notification.title || '通知'}</div>
            <div class="toast-message">${notification.message}</div>
        </div>
        <button class="toast-close" data-id="${notification.id}">&times;</button>
    `;

    container.appendChild(toast);

    toast.querySelector('.toast-close').addEventListener('click', () => {
        store.removeNotification(notification.id);
    });
}

function removeNotification(id) {
    const toast = document.getElementById(`toast-${id}`);
    if (toast) {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => {
            toast.remove();
        }, 300);
    }
}

function updateLoadingOverlay() {
    const state = store.getState();
    const overlay = document.getElementById('loading-overlay');
    const text = document.getElementById('loading-text');

    if (state.loading) {
        overlay.style.display = 'flex';
        if (state.loadingMessage) {
            text.textContent = state.loadingMessage;
        }
    } else {
        overlay.style.display = 'none';
    }
}

function initApp() {
    const state = store.getState();

    store.subscribe((nextState, prevState) => {
        if (nextState.currentPage !== prevState.currentPage) {
            updateNavigation();
        }
        if (nextState.isAuthenticated !== prevState.isAuthenticated) {
            updateNavigation();
        }
        if (nextState.loading !== prevState.loading) {
            updateLoadingOverlay();
        }
        if (nextState.notifications !== prevState.notifications) {
            const prevIds = prevState.notifications.map(n => n.id);
            const newNotifications = nextState.notifications.filter(n => !prevIds.includes(n.id));
            newNotifications.forEach(n => showNotification(n));

            const nextIds = nextState.notifications.map(n => n.id);
            const removedIds = prevIds.filter(id => !nextIds.includes(id));
            removedIds.forEach(id => removeNotification(id));
        }
    });

    updateNavigation();

    if (state.isAuthenticated) {
        router.navigate('dashboard');
    } else {
        router.navigate('home');
    }

    const logo = document.querySelector('.logo');
    if (logo) {
        logo.addEventListener('click', (e) => {
            e.preventDefault();
            const state = store.getState();
            if (state.isAuthenticated) {
                router.navigate('dashboard');
            } else {
                router.navigate('home');
            }
        });
    }
}

window.addEventListener('auth:logout', () => {
    store.clearUser();
    updateNavigation();
    router.navigate('home');
});

document.addEventListener('DOMContentLoaded', initApp);

export { router, store, api };
