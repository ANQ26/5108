import store from '../store/index.js';
import router from '../router/index.js';

function renderHomePage(container) {
    const state = store.getState();
    
    container.innerHTML = `
        <div class="page-hero">
            <div class="hero-content">
                <div class="hero-badge">
                    <span class="badge badge-primary">AI 驱动</span>
                </div>
                <h1 class="hero-title">
                    智能文本转视频
                    <span class="hero-highlight">Text2Video</span>
                </h1>
                <p class="hero-description">
                    通过自然语言指令，自动生成包含动态图表、转场特效及配乐的专业视频。
                    支持营销文案、代码提交日志、Excel报表等多种数据源。
                </p>
                <div class="hero-actions">
                    ${state.isAuthenticated ? `
                        <button class="btn btn-primary btn-lg" id="btn-create-video">
                            <span>🎬</span> 创建视频
                        </button>
                        <button class="btn btn-secondary btn-lg" id="btn-dashboard">
                            <span>📊</span> 控制台
                        </button>
                    ` : `
                        <button class="btn btn-primary btn-lg" id="btn-register">
                            <span>🚀</span> 立即开始
                        </button>
                        <button class="btn btn-secondary btn-lg" id="btn-login">
                            <span>🔐</span> 登录账号
                        </button>
                    `}
                </div>
            </div>
            <div class="hero-visual">
                <div class="hero-preview">
                    <div class="preview-frame">
                        <div class="preview-content">
                            <div class="preview-title">营销数据分析</div>
                            <div class="preview-chart">
                                <div class="chart-bar" style="height: 60%; background: #3B82F6;"></div>
                                <div class="chart-bar" style="height: 75%; background: #10B981;"></div>
                                <div class="chart-bar" style="height: 90%; background: #F59E0B;"></div>
                                <div class="chart-bar" style="height: 70%; background: #EF4444;"></div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div class="features-section">
            <h2 class="section-title">核心功能</h2>
            <div class="features-grid">
                <div class="feature-card">
                    <div class="feature-icon">🤖</div>
                    <h3 class="feature-title">AI 智能解析</h3>
                    <p class="feature-description">
                        基于大语言模型，自动理解您的自然语言指令，生成专业的视频时间轴配置。
                    </p>
                </div>
                <div class="feature-card">
                    <div class="feature-icon">📊</div>
                    <h3 class="feature-title">动态图表</h3>
                    <p class="feature-description">
                        支持折线图、柱状图、饼图等多种图表类型，数据可视化呈现更加生动。
                    </p>
                </div>
                <div class="feature-card">
                    <div class="feature-icon">✨</div>
                    <h3 class="feature-title">精美转场</h3>
                    <p class="feature-description">
                        提供淡入淡出、滑入滑出、缩放、旋转等多种转场特效，视频更加专业。
                    </p>
                </div>
                <div class="feature-card">
                    <div class="feature-icon">🎵</div>
                    <h3 class="feature-title">配乐支持</h3>
                    <p class="feature-description">
                        支持添加背景音乐，自动同步视频节奏，提升整体观看体验。
                    </p>
                </div>
                <div class="feature-card">
                    <div class="feature-icon">📁</div>
                    <h3 class="feature-title">多格式支持</h3>
                    <p class="feature-description">
                        支持 Excel、CSV、JSON、Markdown、纯文本等多种数据格式导入。
                    </p>
                </div>
                <div class="feature-card">
                    <div class="feature-icon">⚡</div>
                    <h3 class="feature-title">高性能渲染</h3>
                    <p class="feature-description">
                        使用无头浏览器进行高并发渲染，支持 4K 分辨率输出，画质清晰细腻。
                    </p>
                </div>
            </div>
        </div>

        <div class="how-it-works">
            <h2 class="section-title">工作流程</h2>
            <div class="steps-grid">
                <div class="step-item">
                    <div class="step-number">1</div>
                    <h3 class="step-title">输入指令</h3>
                    <p class="step-description">
                        用自然语言描述您想要的视频内容，支持上传数据文件。
                    </p>
                </div>
                <div class="step-arrow">→</div>
                <div class="step-item">
                    <div class="step-number">2</div>
                    <h3 class="step-title">AI 处理</h3>
                    <p class="step-description">
                        大语言模型智能解析指令，生成时间轴配置和图表数据。
                    </p>
                </div>
                <div class="step-arrow">→</div>
                <div class="step-item">
                    <div class="step-number">3</div>
                    <h3 class="step-title">模板渲染</h3>
                    <p class="step-description">
                        生成 HTML5 时间轴模板，应用转场特效和动画效果。
                    </p>
                </div>
                <div class="step-arrow">→</div>
                <div class="step-item">
                    <div class="step-number">4</div>
                    <h3 class="step-title">视频输出</h3>
                    <p class="step-description">
                        无头浏览器渲染帧序列，FFmpeg 编码输出 MP4 格式视频。
                    </p>
                </div>
            </div>
        </div>
    `;

    const btnCreateVideo = container.querySelector('#btn-create-video');
    const btnDashboard = container.querySelector('#btn-dashboard');
    const btnRegister = container.querySelector('#btn-register');
    const btnLogin = container.querySelector('#btn-login');

    if (btnCreateVideo) {
        btnCreateVideo.addEventListener('click', () => {
            router.navigate('dashboard');
        });
    }

    if (btnDashboard) {
        btnDashboard.addEventListener('click', () => {
            router.navigate('dashboard');
        });
    }

    if (btnRegister) {
        btnRegister.addEventListener('click', () => {
            router.navigate('register');
        });
    }

    if (btnLogin) {
        btnLogin.addEventListener('click', () => {
            router.navigate('login');
        });
    }
}

export default renderHomePage;
