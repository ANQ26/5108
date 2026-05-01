import store from '../store/index.js';

class Router {
    constructor() {
        this.routes = {};
        this.currentRoute = null;
        this.guards = [];
    }

    register(path, handler, options = {}) {
        this.routes[path] = {
            path,
            handler,
            ...options
        };
    }

    addGuard(guard) {
        this.guards.push(guard);
    }

    async navigate(path, params = {}) {
        const route = this.routes[path];
        
        if (!route) {
            console.error(`Route not found: ${path}`);
            return;
        }

        for (const guard of this.guards) {
            const result = await guard(path, route);
            if (result === false) {
                return;
            }
            if (typeof result === 'string') {
                await this.navigate(result);
                return;
            }
        }

        this.currentRoute = { path, params };
        store.setCurrentPage(path);
        
        if (route.handler) {
            await route.handler(params);
        }
    }

    getCurrentRoute() {
        return this.currentRoute;
    }
}

const router = new Router();

router.addGuard((path, route) => {
    const state = store.getState();
    const protectedRoutes = ['dashboard', 'tasks', 'files', 'create'];
    
    if (protectedRoutes.includes(path) && !state.isAuthenticated) {
        store.showWarning('请先登录');
        return 'login';
    }
    
    const publicRoutes = ['login', 'register'];
    if (publicRoutes.includes(path) && state.isAuthenticated) {
        return 'dashboard';
    }
    
    return true;
});

export default router;
