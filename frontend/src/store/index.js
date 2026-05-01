class Store {
    constructor() {
        this.state = {
            user: null,
            isAuthenticated: false,
            currentPage: 'home',
            loading: false,
            notifications: [],
            tasks: {
                list: [],
                total: 0,
                page: 1,
                pageSize: 20
            },
            files: {
                list: [],
                total: 0,
                page: 1,
                pageSize: 20
            },
            currentTask: null,
            currentFile: null
        };
        
        this.listeners = new Map();
        this._initFromStorage();
    }

    _initFromStorage() {
        try {
            const token = localStorage.getItem('auth_token');
            const userStr = localStorage.getItem('current_user');
            
            if (token && userStr) {
                const user = JSON.parse(userStr);
                this.state.user = user;
                this.state.isAuthenticated = true;
            }
        } catch (e) {
            console.error('Failed to initialize from storage:', e);
        }
    }

    getState() {
        return { ...this.state };
    }

    setState(updates) {
        const prevState = { ...this.state };
        this.state = { ...this.state, ...updates };
        this._notifyListeners(prevState, this.state);
    }

    subscribe(listener) {
        const id = Symbol('listener');
        this.listeners.set(id, listener);
        return () => this.listeners.delete(id);
    }

    _notifyListeners(prevState, nextState) {
        this.listeners.forEach(listener => {
            listener(nextState, prevState);
        });
    }

    setUser(user, token) {
        if (token) {
            localStorage.setItem('auth_token', token);
        }
        if (user) {
            localStorage.setItem('current_user', JSON.stringify(user));
        }
        this.setState({
            user,
            isAuthenticated: !!user
        });
    }

    clearUser() {
        localStorage.removeItem('auth_token');
        localStorage.removeItem('current_user');
        this.setState({
            user: null,
            isAuthenticated: false
        });
    }

    setCurrentPage(page) {
        this.setState({ currentPage: page });
    }

    setLoading(loading) {
        this.setState({ loading });
    }

    addNotification(notification) {
        const id = Date.now();
        const newNotification = {
            id,
            type: 'info',
            ...notification
        };
        
        this.setState({
            notifications: [...this.state.notifications, newNotification]
        });

        setTimeout(() => {
            this.removeNotification(id);
        }, notification.duration || 5000);

        return id;
    }

    removeNotification(id) {
        this.setState({
            notifications: this.state.notifications.filter(n => n.id !== id)
        });
    }

    showSuccess(message, title = '成功') {
        return this.addNotification({
            type: 'success',
            title,
            message
        });
    }

    showError(message, title = '错误') {
        return this.addNotification({
            type: 'error',
            title,
            message
        });
    }

    showWarning(message, title = '警告') {
        return this.addNotification({
            type: 'warning',
            title,
            message
        });
    }

    showInfo(message, title = '信息') {
        return this.addNotification({
            type: 'info',
            title,
            message
        });
    }

    setTasks(data) {
        this.setState({
            tasks: {
                list: data.items || data.tasks || [],
                total: data.total || 0,
                page: data.page || 1,
                pageSize: data.page_size || data.pageSize || 20
            }
        });
    }

    setFiles(data) {
        this.setState({
            files: {
                list: data.items || data.files || [],
                total: data.total || 0,
                page: data.page || 1,
                pageSize: data.page_size || data.pageSize || 20
            }
        });
    }

    setCurrentTask(task) {
        this.setState({ currentTask: task });
    }

    setCurrentFile(file) {
        this.setState({ currentFile: file });
    }
}

const store = new Store();

window.addEventListener('auth:logout', () => {
    store.clearUser();
    store.setCurrentPage('login');
    store.showWarning('您的登录状态已过期，请重新登录');
});

export default store;
