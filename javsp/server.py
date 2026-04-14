"""JavSP Web 配置管理后台
通过浏览器可视化编辑 config.yml，零额外依赖。
启动方式: python -m javsp.server 或 poetry run server
"""
import os
import json
import logging
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler

from javsp.lib import resource_path

logger = logging.getLogger(__name__)

# 默认端口
DEFAULT_PORT = 8088
# config.yml 路径
CONFIG_PATH = resource_path('config.yml')


def read_config_text() -> str:
    """读取 config.yml 的原始文本"""
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return f.read()


def write_config_text(text: str):
    """将文本写回 config.yml（保留注释和格式）"""
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        f.write(text)


def parse_simple_yaml(text: str) -> dict:
    """
    极简 YAML 解析器，仅解析 config.yml 中的顶层和二级键值对。
    不依赖 PyYAML，用于向前端提供结构化的配置数据。
    """
    result = {}
    current_section = None
    current_subsection = None

    for line in text.splitlines():
        stripped = line.strip()
        # 跳过注释和空行
        if not stripped or stripped.startswith('#'):
            continue
        # 去掉行内注释
        value_part = stripped.split('#')[0].rstrip()

        # 顶层 key（无缩进）
        if not line.startswith(' ') and not line.startswith('\t') and ':' in value_part:
            key = value_part.split(':')[0].strip()
            val = ':'.join(value_part.split(':')[1:]).strip()
            if val:
                result[key] = val
            else:
                result[key] = {}
                current_section = key
                current_subsection = None
            continue

        # 二级 key（2空格缩进）
        indent = len(line) - len(line.lstrip())
        if indent == 2 and current_section and ':' in value_part:
            key = value_part.split(':')[0].strip()
            val = ':'.join(value_part.split(':')[1:]).strip()
            if isinstance(result.get(current_section), dict):
                if val:
                    # 处理列表值 [a, b, c]
                    if val.startswith('[') and val.endswith(']'):
                        items = [i.strip().strip("'\"") for i in val[1:-1].split(',')]
                        result[current_section][key] = items
                    elif val in ('true', 'yes'):
                        result[current_section][key] = True
                    elif val in ('false', 'no'):
                        result[current_section][key] = False
                    elif val == 'null':
                        result[current_section][key] = None
                    else:
                        result[current_section][key] = val.strip("'\"")
                else:
                    result[current_section][key] = {}
                    current_subsection = key

        # 三级 key（4空格缩进）
        elif indent == 4 and current_section and current_subsection and ':' in value_part:
            key = value_part.split(':')[0].strip()
            val = ':'.join(value_part.split(':')[1:]).strip()
            parent = result.get(current_section, {}).get(current_subsection)
            if isinstance(parent, dict):
                if val:
                    if val.startswith('[') and val.endswith(']'):
                        items = [i.strip().strip("'\"") for i in val[1:-1].split(',')]
                        parent[key] = items
                    elif val in ('true', 'yes'):
                        parent[key] = True
                    elif val in ('false', 'no'):
                        parent[key] = False
                    elif val == 'null':
                        parent[key] = None
                    else:
                        parent[key] = val.strip("'\"")
                else:
                    parent[key] = {}

    return result


def update_config_value(text: str, key_path: str, new_value: str) -> str:
    """
    在 config.yml 原始文本中，精准替换指定路径的值。
    key_path 格式: "section.key" 或 "section.subsection.key"
    保留注释和格式。
    """
    parts = key_path.split('.')
    lines = text.splitlines()
    result_lines = []
    found_sections = []
    
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        
        # 追踪当前的 section 层级
        if ':' in stripped and not stripped.startswith('#'):
            key = stripped.split(':')[0].strip()
            if indent == 0:
                found_sections = [key]
            elif indent == 2 and len(found_sections) >= 1:
                found_sections = [found_sections[0], key]
            elif indent == 4 and len(found_sections) >= 2:
                found_sections = [found_sections[0], found_sections[1], key]
            
            # 检查是否匹配目标路径
            if found_sections == parts:
                # 找到了目标行，替换值
                colon_pos = line.index(':')
                # 保留行内注释
                after_colon = line[colon_pos + 1:]
                comment = ''
                if '#' in after_colon:
                    # 找到非引号内的 # 作为注释
                    in_quote = False
                    for ci, c in enumerate(after_colon):
                        if c in ("'", '"'):
                            in_quote = not in_quote
                        elif c == '#' and not in_quote:
                            comment = ' ' + after_colon[ci:]
                            break
                
                new_line = line[:colon_pos + 1] + ' ' + new_value + comment
                result_lines.append(new_line)
                continue
        
        result_lines.append(line)
    
    return '\n'.join(result_lines)


# 内嵌的 HTML 前端页面
HTML_PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JavSP 配置管理</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }

:root {
    --bg-primary: #0d1117;
    --bg-secondary: #161b22;
    --bg-card: #1c2128;
    --bg-input: #0d1117;
    --border: #30363d;
    --border-focus: #58a6ff;
    --text-primary: #e6edf3;
    --text-secondary: #8b949e;
    --text-muted: #484f58;
    --accent: #58a6ff;
    --accent-hover: #79c0ff;
    --success: #3fb950;
    --warning: #d29922;
    --danger: #f85149;
    --gradient-start: #58a6ff;
    --gradient-end: #bc8cff;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', Helvetica, Arial, sans-serif;
    background: var(--bg-primary);
    color: var(--text-primary);
    line-height: 1.6;
    min-height: 100vh;
}

.header {
    background: linear-gradient(135deg, var(--bg-secondary) 0%, #1a1f2e 100%);
    border-bottom: 1px solid var(--border);
    padding: 20px 0;
    position: sticky;
    top: 0;
    z-index: 100;
    backdrop-filter: blur(10px);
}

.header-inner {
    max-width: 1200px;
    margin: 0 auto;
    padding: 0 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.logo {
    display: flex;
    align-items: center;
    gap: 12px;
}

.logo h1 {
    font-size: 22px;
    font-weight: 700;
    background: linear-gradient(135deg, var(--gradient-start), var(--gradient-end));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.logo .badge {
    font-size: 11px;
    background: rgba(88, 166, 255, 0.15);
    color: var(--accent);
    padding: 2px 8px;
    border-radius: 12px;
    border: 1px solid rgba(88, 166, 255, 0.3);
}

.header-actions {
    display: flex;
    gap: 10px;
}

.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 24px;
}

.tabs {
    display: flex;
    gap: 4px;
    margin-bottom: 24px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 0;
}

.tab {
    padding: 10px 20px;
    cursor: pointer;
    color: var(--text-secondary);
    border: none;
    background: none;
    font-size: 14px;
    font-weight: 500;
    border-bottom: 2px solid transparent;
    transition: all 0.2s;
}

.tab:hover { color: var(--text-primary); }

.tab.active {
    color: var(--accent);
    border-bottom-color: var(--accent);
}

.tab-content { display: none; }
.tab-content.active { display: block; }

.card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 24px;
    margin-bottom: 20px;
    transition: border-color 0.2s;
}

.card:hover { border-color: rgba(88, 166, 255, 0.3); }

.card-title {
    font-size: 16px;
    font-weight: 600;
    margin-bottom: 16px;
    display: flex;
    align-items: center;
    gap: 8px;
}

.card-title .icon { font-size: 18px; }

.form-group {
    margin-bottom: 16px;
    display: grid;
    grid-template-columns: 200px 1fr;
    gap: 12px;
    align-items: center;
}

.form-group label {
    font-size: 13px;
    color: var(--text-secondary);
    font-weight: 500;
}

.form-group .hint {
    grid-column: 2;
    font-size: 12px;
    color: var(--text-muted);
    margin-top: -8px;
}

input[type="text"], input[type="number"], select, textarea {
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 12px;
    color: var(--text-primary);
    font-size: 13px;
    font-family: inherit;
    transition: border-color 0.2s, box-shadow 0.2s;
    width: 100%;
}

input:focus, select:focus, textarea:focus {
    outline: none;
    border-color: var(--border-focus);
    box-shadow: 0 0 0 3px rgba(88, 166, 255, 0.1);
}

.toggle {
    position: relative;
    width: 44px;
    height: 24px;
    cursor: pointer;
}

.toggle input { display: none; }

.toggle .slider {
    position: absolute;
    inset: 0;
    background: var(--border);
    border-radius: 24px;
    transition: background 0.3s;
}

.toggle .slider::before {
    content: '';
    position: absolute;
    width: 18px;
    height: 18px;
    left: 3px;
    bottom: 3px;
    background: white;
    border-radius: 50%;
    transition: transform 0.3s;
}

.toggle input:checked + .slider { background: var(--accent); }
.toggle input:checked + .slider::before { transform: translateX(20px); }

.btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 8px 16px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--bg-secondary);
    color: var(--text-primary);
    transition: all 0.2s;
}

.btn:hover {
    background: var(--bg-card);
    border-color: var(--text-muted);
}

.btn-primary {
    background: linear-gradient(135deg, #238636, #2ea043);
    border-color: #238636;
    color: white;
}

.btn-primary:hover {
    background: linear-gradient(135deg, #2ea043, #3fb950);
    border-color: #3fb950;
}

.btn-danger {
    border-color: var(--danger);
    color: var(--danger);
}

.btn-danger:hover {
    background: rgba(248, 81, 73, 0.1);
}

/* 原始编辑器 */
#raw-editor {
    width: 100%;
    min-height: 600px;
    font-family: 'SF Mono', 'Fira Code', 'JetBrains Mono', monospace;
    font-size: 13px;
    line-height: 1.6;
    tab-size: 2;
    resize: vertical;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px;
    color: var(--text-primary);
}

#raw-editor:focus {
    border-color: var(--border-focus);
    box-shadow: 0 0 0 3px rgba(88, 166, 255, 0.1);
}

/* Toast 通知 */
.toast {
    position: fixed;
    top: 80px;
    right: 24px;
    padding: 12px 20px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
    z-index: 1000;
    transform: translateX(120%);
    transition: transform 0.3s ease;
    display: flex;
    align-items: center;
    gap: 8px;
}

.toast.show { transform: translateX(0); }

.toast.success {
    background: rgba(63, 185, 80, 0.15);
    border: 1px solid rgba(63, 185, 80, 0.4);
    color: var(--success);
}

.toast.error {
    background: rgba(248, 81, 73, 0.15);
    border: 1px solid rgba(248, 81, 73, 0.4);
    color: var(--danger);
}

/* 爬虫排序列表 */
.crawler-list {
    list-style: none;
    padding: 0;
}

.crawler-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 12px;
    margin-bottom: 4px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    cursor: grab;
    transition: all 0.2s;
    font-size: 13px;
}

.crawler-item:hover {
    border-color: var(--accent);
    background: rgba(88, 166, 255, 0.05);
}

.crawler-item .drag-handle {
    color: var(--text-muted);
    font-size: 16px;
    cursor: grab;
}

.crawler-item.dragging {
    opacity: 0.5;
    border-color: var(--accent);
}

.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--success);
    display: inline-block;
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
}

@media (max-width: 768px) {
    .form-group {
        grid-template-columns: 1fr;
    }
    .header-inner {
        flex-direction: column;
        gap: 12px;
    }
}
</style>
</head>
<body>

<div class="header">
    <div class="header-inner">
        <div class="logo">
            <h1>⚡ JavSP 配置管理</h1>
            <span class="badge">Web UI</span>
            <span class="status-dot"></span>
        </div>
        <div class="header-actions">
            <button class="btn btn-primary" onclick="saveConfig()">💾 保存配置</button>
            <button class="btn" onclick="reloadConfig()">🔄 重新加载</button>
        </div>
    </div>
</div>

<div class="container">
    <div class="tabs">
        <button class="tab active" onclick="switchTab('general')">⚙️ 基础设置</button>
        <button class="tab" onclick="switchTab('crawler')">🕷️ 爬虫配置</button>
        <button class="tab" onclick="switchTab('naming')">📁 命名规则</button>
        <button class="tab" onclick="switchTab('translate')">🌐 翻译设置</button>
        <button class="tab" onclick="switchTab('raw')">📝 原始编辑</button>
    </div>

    <!-- 基础设置 -->
    <div id="tab-general" class="tab-content active">
        <div class="card">
            <div class="card-title"><span class="icon">🌐</span> 网络设置</div>
            <div class="form-group">
                <label>代理类型</label>
                <select id="cfg-proxy-type" style="width:auto;min-width:160px;">
                    <option value="">禁用代理</option>
                    <option value="http">HTTP</option>
                    <option value="socks5">SOCKS5</option>
                    <option value="socks5h">SOCKS5H（远程DNS）</option>
                </select>
            </div>
            <div class="form-group">
                <label>代理地址</label>
                <input type="text" id="cfg-proxy-addr" placeholder="127.0.0.1:7890">
                <span class="hint">格式：IP:端口，如 127.0.0.1:7890</span>
            </div>
            <div class="form-group">
                <label>重试次数</label>
                <input type="number" id="cfg-retry" min="0" max="10" value="3">
            </div>
            <div class="form-group">
                <label>请求超时</label>
                <input type="text" id="cfg-timeout" placeholder="PT10S" value="PT10S">
                <span class="hint">ISO 8601 格式，PT10S = 10秒</span>
            </div>
        </div>

        <div class="card">
            <div class="card-title"><span class="icon">📂</span> 扫描设置</div>
            <div class="form-group">
                <label>输入目录</label>
                <input type="text" id="cfg-input-dir" placeholder="留空则运行时手动选择">
            </div>
            <div class="form-group">
                <label>最小文件大小</label>
                <input type="text" id="cfg-min-size" value="232MiB">
            </div>
            <div class="form-group">
                <label>跳过已有 NFO 的目录</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-skip-nfo" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>手动确认番号</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-manual" checked>
                    <span class="slider"></span>
                </label>
            </div>
        </div>

        <div class="card">
            <div class="card-title"><span class="icon">🖼️</span> 封面与图片</div>
            <div class="form-group">
                <label>下载高清封面</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-highres" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>添加水印标签</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-add-label">
                    <span class="slider"></span>
                </label>
                <span class="hint">在封面上标记 "字幕" / "无码" 等水印</span>
            </div>
            <div class="form-group">
                <label>下载剧照</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-extra-fanarts" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>AI 裁剪引擎</label>
                <select id="cfg-crop-engine">
                    <option value="null">禁用</option>
                    <option value="slimeface">Slimeface (推荐)</option>
                </select>
            </div>
        </div>

        <div class="card">
            <div class="card-title"><span class="icon">🔧</span> 其他</div>
            <div class="form-group">
                <label>检查更新</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-check-update" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>自动更新</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-auto-update">
                    <span class="slider"></span>
                </label>
            </div>
        </div>
    </div>

    <!-- 爬虫配置 -->
    <div id="tab-crawler" class="tab-content">
        <div class="card">
            <div class="card-title"><span class="icon">🕷️</span> 普通番号 爬虫优先级（拖拽排序）</div>
            <ul class="crawler-list" id="crawler-normal"></ul>
        </div>
        <div class="card">
            <div class="card-title"><span class="icon">🎬</span> FC2 爬虫优先级</div>
            <ul class="crawler-list" id="crawler-fc2"></ul>
        </div>
        <div class="card">
            <div class="card-title"><span class="icon">⚙️</span> 爬虫选项</div>
            <div class="form-group">
                <label>使用 JavDB 封面</label>
                <select id="cfg-javdb-cover">
                    <option value="fallback">Fallback（优先其他源）</option>
                    <option value="yes">总是使用</option>
                    <option value="no">从不使用</option>
                </select>
                <span class="hint">JavDB 封面可能带水印，建议 Fallback</span>
            </div>
            <div class="form-group">
                <label>统一女优艺名</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-normalize-actress" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>尊重网站番号</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-respect-avid" checked>
                    <span class="slider"></span>
                </label>
                <span class="hint">启用时会对番号大小写等进行更正</span>
            </div>
            <div class="form-group">
                <label>刮削间隔</label>
                <input type="text" id="cfg-sleep" value="PT1S" placeholder="PT1S">
                <span class="hint">每部影片刮削后的等待时间</span>
            </div>
        </div>
    </div>

    <!-- 命名规则 -->
    <div id="tab-naming" class="tab-content">
        <div class="card">
            <div class="card-title"><span class="icon">📁</span> 路径模板</div>
            <div class="form-group">
                <label>移动文件</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-move-files" checked>
                    <span class="slider"></span>
                </label>
                <span class="hint">关闭后只生成 NFO，不移动文件</span>
            </div>
            <div class="form-group">
                <label>输出目录模板</label>
                <input type="text" id="cfg-output-pattern" value="#整理完成/{actress}/[{num}] {title}">
            </div>
            <div class="form-group">
                <label>文件名模板</label>
                <input type="text" id="cfg-basename-pattern" value="{num}">
            </div>
            <div class="form-group">
                <label>NFO 标题模板</label>
                <input type="text" id="cfg-nfo-title" value="{num} {title}">
            </div>
            <div class="form-group">
                <label>最大路径长度</label>
                <input type="number" id="cfg-path-max" value="250">
            </div>
            <div class="form-group">
                <label>最大女优数</label>
                <input type="number" id="cfg-max-actress" value="10" min="1" max="50">
            </div>
            <div class="form-group">
                <label>使用硬链接</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-hard-link">
                    <span class="slider"></span>
                </label>
                <span class="hint">硬链接节省空间，但不是所有文件系统都支持</span>
            </div>
        </div>
        <div class="card">
            <div class="card-title"><span class="icon">📝</span> 模板变量说明</div>
            <div style="font-size:13px;color:var(--text-secondary);line-height:2;">
                <code>{num}</code> 番号 &nbsp;
                <code>{title}</code> 标题 &nbsp;
                <code>{actress}</code> 女优 &nbsp;
                <code>{score}</code> 评分 &nbsp;
                <code>{date}</code> 日期 &nbsp;
                <code>{year}</code> 年份 &nbsp;
                <code>{serial}</code> 系列 &nbsp;
                <code>{director}</code> 导演 &nbsp;
                <code>{producer}</code> 制作商 &nbsp;
                <code>{publisher}</code> 发行商 &nbsp;
                <code>{label}</code> 标签 &nbsp;
                <code>{censor}</code> 有码/无码 &nbsp;
                <code>{genre}</code> 类别
            </div>
        </div>
    </div>

    <!-- 翻译设置 -->
    <div id="tab-translate" class="tab-content">
        <div class="card">
            <div class="card-title"><span class="icon">🌐</span> 翻译引擎</div>
            <div class="form-group">
                <label>翻译引擎</label>
                <select id="cfg-translate-engine">
                    <option value="null">禁用翻译</option>
                    <option value="google">Google 翻译（免费）</option>
                    <option value="bing">Bing 翻译</option>
                    <option value="baidu">百度翻译</option>
                    <option value="claude">Claude (Haiku)</option>
                    <option value="openai">OpenAI / Groq</option>
                </select>
            </div>
            <div class="form-group">
                <label>翻译标题</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-translate-title" checked>
                    <span class="slider"></span>
                </label>
            </div>
            <div class="form-group">
                <label>翻译剧情</label>
                <label class="toggle">
                    <input type="checkbox" id="cfg-translate-plot" checked>
                    <span class="slider"></span>
                </label>
            </div>
        </div>
    </div>

    <!-- 原始编辑 -->
    <div id="tab-raw" class="tab-content">
        <div class="card">
            <div class="card-title"><span class="icon">📝</span> 原始 YAML 编辑器</div>
            <p style="font-size:12px;color:var(--text-muted);margin-bottom:12px;">
                ⚠️ 直接编辑 config.yml 原始内容。所有注释将被完整保留。
            </p>
            <textarea id="raw-editor" spellcheck="false"></textarea>
            <div style="margin-top:12px;display:flex;gap:10px;">
                <button class="btn btn-primary" onclick="saveRaw()">💾 保存原始文件</button>
                <button class="btn btn-danger" onclick="reloadConfig()">↩️ 撤销修改</button>
            </div>
        </div>
    </div>
</div>

<!-- Toast -->
<div class="toast" id="toast"></div>

<script>
// 全局配置文本
let configText = '';

// 页签切换
function switchTab(name) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    event.target.classList.add('active');
    document.getElementById('tab-' + name).classList.add('active');
}

// Toast 通知
function showToast(msg, type) {
    const t = document.getElementById('toast');
    t.textContent = (type === 'success' ? '✅ ' : '❌ ') + msg;
    t.className = 'toast ' + type + ' show';
    setTimeout(() => t.classList.remove('show'), 3000);
}

// 加载配置
async function loadConfig() {
    try {
        const resp = await fetch('/api/config');
        const data = await resp.json();
        configText = data.raw;
        document.getElementById('raw-editor').value = configText;
        populateForm(data.parsed);
        showToast('配置已加载', 'success');
    } catch (e) {
        showToast('加载配置失败: ' + e.message, 'error');
    }
}

// 填充表单
function populateForm(cfg) {
    // 网络 - 拆分代理协议和地址
    const proxyVal = cfg.network?.proxy_server;
    if (proxyVal && proxyVal !== 'null') {
        const proxyMatch = proxyVal.match(/^(https?|socks5h?):\/\/(.+)$/);
        if (proxyMatch) {
            setVal('cfg-proxy-type', proxyMatch[1] === 'https' ? 'http' : proxyMatch[1]);
            setVal('cfg-proxy-addr', proxyMatch[2]);
        } else {
            setVal('cfg-proxy-type', '');
            setVal('cfg-proxy-addr', proxyVal);
        }
    } else {
        setVal('cfg-proxy-type', '');
        setVal('cfg-proxy-addr', '');
    }
    setVal('cfg-retry', cfg.network?.retry);
    setVal('cfg-timeout', cfg.network?.timeout);
    // 扫描
    setVal('cfg-input-dir', cfg.scanner?.input_directory);
    setVal('cfg-min-size', cfg.scanner?.minimum_size);
    setChecked('cfg-skip-nfo', cfg.scanner?.skip_nfo_dir);
    setChecked('cfg-manual', cfg.scanner?.manual);
    // 封面
    setChecked('cfg-highres', cfg.summarizer?.cover?.highres);
    setChecked('cfg-add-label', cfg.summarizer?.cover?.add_label);
    setChecked('cfg-extra-fanarts', cfg.summarizer?.extra_fanarts?.enabled);
    // 其他
    setChecked('cfg-check-update', cfg.other?.check_update);
    setChecked('cfg-auto-update', cfg.other?.auto_update);
    // 爬虫
    setVal('cfg-javdb-cover', cfg.crawler?.use_javdb_cover);
    setChecked('cfg-normalize-actress', cfg.crawler?.normalize_actress_name);
    setChecked('cfg-respect-avid', cfg.crawler?.respect_site_avid);
    setVal('cfg-sleep', cfg.crawler?.sleep_after_scraping);
    // 命名
    setChecked('cfg-move-files', cfg.summarizer?.move_files);
    setVal('cfg-output-pattern', cfg.summarizer?.path?.output_folder_pattern);
    setVal('cfg-basename-pattern', cfg.summarizer?.path?.basename_pattern);
    setVal('cfg-nfo-title', cfg.summarizer?.nfo?.title_pattern);
    setVal('cfg-path-max', cfg.summarizer?.path?.length_maximum);
    setVal('cfg-max-actress', cfg.summarizer?.path?.max_actress_count);
    setChecked('cfg-hard-link', cfg.summarizer?.path?.hard_link);
    // 翻译
    setChecked('cfg-translate-title', cfg.translator?.fields?.title);
    setChecked('cfg-translate-plot', cfg.translator?.fields?.plot);
    // 爬虫列表
    buildCrawlerList('crawler-normal', cfg.crawler?.selection?.normal || []);
    buildCrawlerList('crawler-fc2', cfg.crawler?.selection?.fc2 || []);
}

function setVal(id, val) {
    const el = document.getElementById(id);
    if (el && val !== undefined && val !== null) el.value = val;
    else if (el && val === null) el.value = '';
}

function setChecked(id, val) {
    const el = document.getElementById(id);
    if (el) el.checked = val === true || val === 'yes' || val === 'true';
}

// 爬虫拖拽排序列表
function buildCrawlerList(containerId, items) {
    const ul = document.getElementById(containerId);
    ul.innerHTML = '';
    if (typeof items === 'string') {
        items = items.replace(/[\[\]']/g, '').split(',').map(s => s.trim());
    }
    if (!Array.isArray(items)) return;
    items.forEach(name => {
        const li = document.createElement('li');
        li.className = 'crawler-item';
        li.draggable = true;
        li.innerHTML = '<span class="drag-handle">⋮⋮</span> ' + name;
        li.dataset.name = name;
        li.addEventListener('dragstart', e => { e.target.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; });
        li.addEventListener('dragend', e => { e.target.classList.remove('dragging'); });
        li.addEventListener('dragover', e => {
            e.preventDefault();
            const dragging = ul.querySelector('.dragging');
            const after = getDragAfterElement(ul, e.clientY);
            if (after) ul.insertBefore(dragging, after);
            else ul.appendChild(dragging);
        });
        ul.appendChild(li);
    });
}

function getDragAfterElement(container, y) {
    const els = [...container.querySelectorAll('.crawler-item:not(.dragging)')];
    return els.reduce((closest, child) => {
        const box = child.getBoundingClientRect();
        const offset = y - box.top - box.height / 2;
        if (offset < 0 && offset > closest.offset) return { offset, element: child };
        return closest;
    }, { offset: Number.NEGATIVE_INFINITY }).element;
}

function getCrawlerOrder(containerId) {
    return [...document.querySelectorAll('#' + containerId + ' .crawler-item')].map(el => el.dataset.name);
}

// 收集表单数据
function collectFormData() {
    const updates = {};
    const proxyType = document.getElementById('cfg-proxy-type').value;
    const proxyAddr = document.getElementById('cfg-proxy-addr').value.trim();
    if (proxyType && proxyAddr) {
        updates['network.proxy_server'] = proxyType + '://' + proxyAddr;
    } else {
        updates['network.proxy_server'] = 'null';
    }
    updates['network.retry'] = document.getElementById('cfg-retry').value;
    updates['network.timeout'] = document.getElementById('cfg-timeout').value;
    updates['scanner.input_directory'] = document.getElementById('cfg-input-dir').value || 'null';
    updates['scanner.minimum_size'] = document.getElementById('cfg-min-size').value;
    updates['scanner.skip_nfo_dir'] = document.getElementById('cfg-skip-nfo').checked ? 'yes' : 'no';
    updates['scanner.manual'] = document.getElementById('cfg-manual').checked ? 'yes' : 'no';
    updates['summarizer.move_files'] = document.getElementById('cfg-move-files').checked ? 'true' : 'false';
    updates['other.check_update'] = document.getElementById('cfg-check-update').checked ? 'true' : 'false';
    updates['other.auto_update'] = document.getElementById('cfg-auto-update').checked ? 'true' : 'false';
    updates['crawler.use_javdb_cover'] = document.getElementById('cfg-javdb-cover').value;
    updates['crawler.normalize_actress_name'] = document.getElementById('cfg-normalize-actress').checked ? 'true' : 'false';
    updates['crawler.respect_site_avid'] = document.getElementById('cfg-respect-avid').checked ? 'true' : 'false';
    updates['crawler.sleep_after_scraping'] = document.getElementById('cfg-sleep').value;

    // 命名
    const outPattern = document.getElementById('cfg-output-pattern').value;
    if (outPattern) updates['path.output_folder_pattern'] = "'" + outPattern + "'";
    const basePattern = document.getElementById('cfg-basename-pattern').value;
    if (basePattern) updates['path.basename_pattern'] = "'" + basePattern + "'";
    const nfoTitle = document.getElementById('cfg-nfo-title').value;
    if (nfoTitle) updates['nfo.title_pattern'] = "'" + nfoTitle + "'";

    // 爬虫顺序
    const normalOrder = getCrawlerOrder('crawler-normal');
    if (normalOrder.length > 0) {
        updates['selection.normal'] = '[' + normalOrder.join(', ') + ']';
    }
    const fc2Order = getCrawlerOrder('crawler-fc2');
    if (fc2Order.length > 0) {
        updates['selection.fc2'] = '[' + fc2Order.join(', ') + ']';
    }

    return updates;
}

// 保存配置（结构化表单）
async function saveConfig() {
    try {
        const updates = collectFormData();
        const resp = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ updates })
        });
        const data = await resp.json();
        if (data.ok) {
            showToast('配置已保存', 'success');
            loadConfig();
        } else {
            showToast('保存失败: ' + data.error, 'error');
        }
    } catch (e) {
        showToast('保存失败: ' + e.message, 'error');
    }
}

// 保存原始 YAML
async function saveRaw() {
    try {
        const text = document.getElementById('raw-editor').value;
        const resp = await fetch('/api/config/raw', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ raw: text })
        });
        const data = await resp.json();
        if (data.ok) {
            showToast('原始配置已保存（注释已保留）', 'success');
            loadConfig();
        } else {
            showToast('保存失败: ' + data.error, 'error');
        }
    } catch (e) {
        showToast('保存失败: ' + e.message, 'error');
    }
}

// 重新加载
function reloadConfig() { loadConfig(); }

// 初始化
loadConfig();
</script>
</body>
</html>
'''


class ConfigHandler(BaseHTTPRequestHandler):
    """处理 Web UI 的 HTTP 请求"""

    def log_message(self, format, *args):
        logger.info(f"WebUI: {args[0]}")

    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _send_html(self, html):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))

    def _read_body(self):
        length = int(self.headers.get('Content-Length', 0))
        return self.rfile.read(length).decode('utf-8')

    def do_GET(self):
        if self.path == '/' or self.path == '/index.html':
            self._send_html(HTML_PAGE)

        elif self.path == '/api/config':
            try:
                raw = read_config_text()
                parsed = parse_simple_yaml(raw)
                self._send_json({'raw': raw, 'parsed': parsed})
            except Exception as e:
                self._send_json({'error': str(e)}, 500)

        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == '/api/config':
            try:
                body = json.loads(self._read_body())
                updates = body.get('updates', {})
                text = read_config_text()
                for key_path, new_value in updates.items():
                    text = update_config_value(text, key_path, str(new_value))
                write_config_text(text)
                self._send_json({'ok': True})
            except Exception as e:
                self._send_json({'ok': False, 'error': str(e)}, 500)

        elif self.path == '/api/config/raw':
            try:
                body = json.loads(self._read_body())
                raw = body.get('raw', '')
                write_config_text(raw)
                self._send_json({'ok': True})
            except Exception as e:
                self._send_json({'ok': False, 'error': str(e)}, 500)

        else:
            self.send_error(404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()


def entry():
    """Web UI 入口函数（对应 pyproject.toml 中的 server 命令）"""
    port = int(os.environ.get('JAVSP_PORT', DEFAULT_PORT))
    server = HTTPServer(('0.0.0.0', port), ConfigHandler)
    url = f'http://localhost:{port}'
    print('\n⚡ JavSP 配置管理后台已启动')
    print(f'📍 访问地址: {url}')
    print(f'📄 配置文件: {CONFIG_PATH}')
    print('按 Ctrl+C 停止服务\n')

    # 自动在浏览器中打开
    try:
        webbrowser.open(url)
    except Exception:
        pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n🛑 服务已停止')
        server.server_close()


if __name__ == '__main__':
    entry()
