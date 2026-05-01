import api from '../api/index.js';
import store from '../store/index.js';
import router from '../router/index.js';

function renderRegisterPage(container) {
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
                            <h1 class="auth-title">创建账户</h1>
                            <p class="auth-subtitle text-muted">注册开始使用智能文本转视频</p>
                        </div>

                        <form id="register-form">
                            <div class="grid-2 mb-4">
                                <div class="form-group mb-0">
                                    <label class="form-label">名字</label>
                                    <input 
                                        type="text" 
                                        class="form-input" 
                                        id="first-name" 
                                        name="first_name"
                                        placeholder="名字"
                                        autocomplete="given-name"
                                    >
                                </div>
                                <div class="form-group mb-0">
                                    <label class="form-label">姓氏</label>
                                    <input 
                                        type="text" 
                                        class="form-input" 
                                        id="last-name" 
                                        name="last_name"
                                        placeholder="姓氏"
                                        autocomplete="family-name"
                                    >
                                </div>
                            </div>

                            <div class="form-group">
                                <label class="form-label">用户名</label>
                                <input 
                                    type="text" 
                                    class="form-input" 
                                    id="username" 
                                    name="username"
                                    placeholder="输入用户名"
                                    required
                                    autocomplete="username"
                                >
                                <p class="text-muted text-sm mt-1">
                                    用户名必须至少3个字符，只能包含字母、数字、下划线和连字符
                                </p>
                            </div>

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
                                <label class="form-label">密码</label>
                                <input 
                                    type="password" 
                                    class="form-input" 
                                    id="password" 
                                    name="password"
                                    placeholder="创建一个安全的密码"
                                    required
                                    autocomplete="new-password"
                                >
                                <p class="text-muted text-sm mt-1">
                                    密码必须至少8个字符，包含大小写字母和数字
                                </p>
                            </div>

                            <div class="form-group">
                                <label class="form-label">确认密码</label>
                                <input 
                                    type="password" 
                                    class="form-input" 
                                    id="confirm-password" 
                                    name="confirm_password"
                                    placeholder="再次输入密码"
                                    required
                                    autocomplete="new-password"
                                >
                            </div>

                            <div class="form-group">
                                <label class="checkbox-label flex-start">
                                    <input type="checkbox" id="agree-terms" class="mt-1 mr-2" required>
                                    <span class="text-sm">
                                        我已阅读并同意
                                        <a href="#" class="text-primary">服务条款</a>
                                        和
                                        <a href="#" class="text-primary">隐私政策</a>
                                    </span>
                                </label>
                            </div>

                            <button type="submit" class="btn btn-primary btn-lg w-full mt-4" id="btn-register">
                                <span id="register-btn-text">创建账户</span>
                                <span id="register-btn-loading" class="hidden">
                                    <span class="loading-spinner" style="width: 20px; height: 20px; border-width: 2px;"></span>
                                </span>
                            </button>
                        </form>

                        <div class="auth-divider mt-6">
                            <span class="auth-divider-text text-muted text-sm">或者</span>
                        </div>

                        <div class="text-center mt-6">
                            <p class="text-muted text-sm">
                                已有账户？
                                <a href="#" class="text-primary font-semibold" id="login-link">
                                    立即登录
                                </a>
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    const form = container.querySelector('#register-form');
    const usernameInput = container.querySelector('#username');
    const emailInput = container.querySelector('#email');
    const passwordInput = container.querySelector('#password');
    const confirmPasswordInput = container.querySelector('#confirm-password');
    const firstNameInput = container.querySelector('#first-name');
    const lastNameInput = container.querySelector('#last-name');
    const btnRegister = container.querySelector('#btn-register');
    const btnText = container.querySelector('#register-btn-text');
    const btnLoading = container.querySelector('#register-btn-loading');
    const loginLink = container.querySelector('#login-link');

    loginLink.addEventListener('click', (e) => {
        e.preventDefault();
        router.navigate('login');
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const username = usernameInput.value.trim();
        const email = emailInput.value.trim();
        const password = passwordInput.value;
        const confirmPassword = confirmPasswordInput.value;
        const firstName = firstNameInput.value.trim() || null;
        const lastName = lastNameInput.value.trim() || null;

        if (!username || !email || !password || !confirmPassword) {
            store.showError('请填写所有必填字段');
            return;
        }

        if (password !== confirmPassword) {
            store.showError('两次输入的密码不一致');
            return;
        }

        if (password.length < 8) {
            store.showError('密码必须至少8个字符');
            return;
        }

        const hasUpperCase = /[A-Z]/.test(password);
        const hasLowerCase = /[a-z]/.test(password);
        const hasDigit = /\d/.test(password);

        if (!hasUpperCase || !hasLowerCase || !hasDigit) {
            store.showError('密码必须包含大小写字母和数字');
            return;
        }

        btnRegister.disabled = true;
        btnText.classList.add('hidden');
        btnLoading.classList.remove('hidden');

        try {
            const result = await api.auth.register({
                username,
                email,
                password,
                first_name: firstName,
                last_name: lastName
            });

            if (result.success) {
                store.showSuccess('注册成功！请登录您的账户');
                router.navigate('login');
            } else {
                throw new Error(result.error?.message || '注册失败');
            }

        } catch (error) {
            console.error('Registration error:', error);
            store.showError(error.message || '注册失败，请检查您的输入');
        } finally {
            btnRegister.disabled = false;
            btnText.classList.remove('hidden');
            btnLoading.classList.add('hidden');
        }
    });

    usernameInput.focus();
}

export default renderRegisterPage;
