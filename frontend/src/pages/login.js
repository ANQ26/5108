import api from '../api/index.js';
import store from '../store/index.js';
import router from '../router/index.js';

function renderLoginPage(container) {
    container.innerHTML = `
        <div class="auth-page">
            <div class="auth-container">
                <div class="auth-card card">
                    <div class="card-body">
                        <div class="auth-header text-center mb-6">
                            <div class="logo flex-center mb-4">
                                <span class="logo-icon">🎬</span>
                                <span class="logo-text">Text2Video</span>
                            </div>
                            <h1 class="auth-title">欢迎回来</h1>
                            <p class="auth-subtitle text-muted">登录您的账户继续使用</p>
                        </div>

                        <form id="login-form">
                            <div class="form-group">
                                <label class="form-label">邮箱地址</label>
                                <input 
                                    type="email" 
                                    class="form-input" 
                                    id="email" 
                                    name="email"
                                    placeholder="请输入您的邮箱"
                                    required
                                    autocomplete="email"
                                >
                            </div>

                            <div class="form-group">
                                <label class="form-label">
                                    密码
                                    <a href="#" class="forgot-password text-sm text-primary ml-auto" id="forgot-password-link">
                                        忘记密码？
                                    </a>
                                </label>
                                <input 
                                    type="password" 
                                    class="form-input" 
                                    id="password" 
                                    name="password"
                                    placeholder="请输入您的密码"
                                    required
                                    autocomplete="current-password"
                                >
                            </div>

                            <div class="form-group">
                                <label class="checkbox-label flex-center">
                                    <input type="checkbox" id="remember-me" class="mr-2">
                                    <span class="text-sm">记住我</span>
                                </label>
                            </div>

                            <button type="submit" class="btn btn-primary btn-lg w-full mt-4" id="btn-login">
                                <span id="login-btn-text">登录</span>
                                <span id="login-btn-loading" class="hidden">
                                    <span class="loading-spinner" style="width: 20px; height: 20px; border-width: 2px;"></span>
                                </span>
                            </button>
                        </form>

                        <div class="auth-divider mt-6">
                            <span class="auth-divider-text text-muted text-sm">或者</span>
                        </div>

                        <div class="text-center mt-6">
                            <p class="text-muted text-sm">
                                还没有账户？
                                <a href="#" class="text-primary font-semibold" id="register-link">
                                    立即注册
                                </a>
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    const form = container.querySelector('#login-form');
    const emailInput = container.querySelector('#email');
    const passwordInput = container.querySelector('#password');
    const btnLogin = container.querySelector('#btn-login');
    const btnText = container.querySelector('#login-btn-text');
    const btnLoading = container.querySelector('#login-btn-loading');
    const registerLink = container.querySelector('#register-link');
    const forgotLink = container.querySelector('#forgot-password-link');

    registerLink.addEventListener('click', (e) => {
        e.preventDefault();
        router.navigate('register');
    });

    forgotLink.addEventListener('click', (e) => {
        e.preventDefault();
        store.showInfo('密码重置功能开发中，请联系管理员');
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const email = emailInput.value.trim();
        const password = passwordInput.value;

        if (!email || !password) {
            store.showError('请填写所有必填字段');
            return;
        }

        btnLogin.disabled = true;
        btnText.classList.add('hidden');
        btnLoading.classList.remove('hidden');

        try {
            const result = await api.auth.login({
                email,
                password
            });

            if (result.success) {
                store.setUser(result.data.user, result.data.access_token);
                store.showSuccess(`欢迎回来，${result.data.user.username || result.data.user.email}！`);
                router.navigate('dashboard');
            } else {
                throw new Error(result.error?.message || '登录失败');
            }

        } catch (error) {
            console.error('Login error:', error);
            store.showError(error.message || '登录失败，请检查您的邮箱和密码');
        } finally {
            btnLogin.disabled = false;
            btnText.classList.remove('hidden');
            btnLoading.classList.add('hidden');
        }
    });

    emailInput.focus();
}

export default renderLoginPage;
